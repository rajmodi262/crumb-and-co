"""FastAPI backend — REST + SSE endpoints for the content pipeline.

All Section 11 endpoints implemented. The frontend talks ONLY to this API,
never imports agent code directly.
"""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend import db
from backend.models import (
    Asset,
    HealthResponse,
    HITLAction,
    HITLRequest,
    HITLResponse,
    HITLStatus,
    RunListItem,
    RunState,
    RunStatus,
    StartRunRequest,
    StartRunResponse,
)
from backend.sse import get_recent_events, tail_trace

# ── App Setup ──────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the database on startup and sweep zombie runs — any run
    still marked 'running' died with the previous server process."""
    db.init_db()
    for stale in db.list_runs()[:20]:
        if stale.status == "running":
            state = db.get_run(stale.run_id)
            if state:
                state.status = RunStatus.FAILED
                db.update_run(state)
    yield


app = FastAPI(
    title="Crumb & Co. Content Pipeline API",
    description="Multi-agent AI system for generating first-week social media content",
    version="1.0.0",
    lifespan=lifespan,
)

# Dev-only CORS: explicit localhost origins (a wildcard origin combined with
# allow_credentials=True is rejected by browsers per the CORS spec).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")

# In-memory store for active runs (for HITL resume)
_active_runs: dict[str, dict] = {}


def _ensure_oven_free() -> None:
    """One bake at a time — overlapping runs write to the same output paths
    and would clobber each other's images mid-generation. Only ACTIVE runs
    block (zombie 'running' rows from a killed server age out after 20 min)."""
    from datetime import datetime, timedelta, timezone

    for existing_run in db.list_runs()[:5]:
        if existing_run.status != "running":
            continue
        try:
            started = datetime.fromisoformat(existing_run.started_at.replace("Z", "+00:00"))
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            age = datetime.now(timezone.utc) - started
        except ValueError:
            continue
        if age < timedelta(minutes=20):
            raise HTTPException(
                status_code=409,
                detail=f"A bake is already in the oven (run {existing_run.run_id[:8]}). "
                       "Wait for it to finish before firing again.",
            )


# ── Endpoints ──────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health_check():
    """Liveness check."""
    return HealthResponse(status="healthy", version="1.0.0")


@app.post("/runs", response_model=StartRunResponse, tags=["runs"])
async def start_run(request: StartRunRequest, background_tasks: BackgroundTasks):
    """Start a new pipeline run. Returns run_id immediately.

    The pipeline runs in the background. Track progress via /runs/{id}/trace SSE.
    """
    _ensure_oven_free()

    run_state = RunState(status=RunStatus.RUNNING)

    # Persist to SQLite
    db.create_run(run_state)

    # Store run config
    _active_runs[run_state.run_id] = {
        "auto_approve": request.auto_approve,
        "offline": request.offline,
        "hitl_events": {},
    }

    # Run pipeline in background
    background_tasks.add_task(
        _run_pipeline_background,
        run_state.run_id,
        request.auto_approve,
        request.offline,
        {"website_url": request.website_url, "instagram_handle": request.instagram_handle}
        if (request.website_url or request.instagram_handle)
        else None,
    )

    return StartRunResponse(run_id=run_state.run_id, status="started")


@app.get("/runs", response_model=list[RunListItem], tags=["runs"])
async def list_runs():
    """List all runs (newest first) from SQLite."""
    return db.list_runs()


@app.get("/runs/{run_id}", tags=["runs"])
async def get_run(run_id: str):
    """Get full current state snapshot for a run."""
    run_state = db.get_run(run_id)
    if run_state is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    return run_state.model_dump()


@app.get("/runs/{run_id}/trace", tags=["runs"])
async def stream_trace(run_id: str):
    """SSE stream of new trace.jsonl lines for this run."""
    return StreamingResponse(
        tail_trace(run_id=run_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/runs/{run_id}/events", tags=["runs"])
async def get_run_events(run_id: str, limit: int = 1000):
    """All recorded trace events for a run (non-streaming) — powers Run Replay."""
    return await get_recent_events(run_id=run_id, limit=limit)


@app.post("/runs/{run_id}/hitl/{gate}", response_model=HITLResponse, tags=["runs"])
async def submit_hitl(run_id: str, gate: str, request: HITLRequest):
    """Submit HITL approval/rejection for a gate.

    Valid gates: after_analysis, after_strategy, before_generation
    """
    valid_gates = ["after_analysis", "after_strategy", "before_generation"]
    if gate not in valid_gates:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid gate '{gate}'. Must be one of: {valid_gates}",
        )

    run_state = db.get_run(run_id)
    if run_state is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

    # Update HITL state
    hitl_gate = getattr(run_state.hitl, gate)
    if request.action == HITLAction.APPROVE:
        hitl_gate.status = HITLStatus.APPROVED
    else:
        hitl_gate.status = HITLStatus.REJECTED
    hitl_gate.feedback = request.feedback

    # Resume run status
    run_state.status = RunStatus.RUNNING
    db.update_run(run_state)

    # Signal the orchestrator to resume (if active)
    if run_id in _active_runs:
        _active_runs[run_id]["hitl_events"][gate] = {
            "action": request.action.value,
            "feedback": request.feedback,
        }

    return HITLResponse(
        run_id=run_id,
        gate=gate,
        status=hitl_gate.status.value,
    )


@app.get("/runs/{run_id}/assets", response_model=list[Asset], tags=["runs"])
async def get_assets(run_id: str):
    """List the 7 assets with QA status for a run."""
    run_state = db.get_run(run_id)
    if run_state is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    return run_state.assets


# ── Background Pipeline Runner ─────────────────────────────────────────

async def _run_pipeline_background(
    run_id: str,
    auto_approve: bool = False,
    offline: bool = False,
    business_source: Optional[dict] = None,
) -> None:
    """Run the full pipeline in a background task.

    This wraps the orchestrator and updates the database as it progresses.
    """
    try:
        from agents.orchestrator import run_pipeline

        # Run the pipeline (this is the main execution)
        await asyncio.to_thread(
            run_pipeline,
            run_id=run_id,
            auto_approve=auto_approve,
            offline=offline,
            hitl_callback=lambda gate: _wait_for_hitl(run_id, gate, auto_approve),
            business_source=business_source,
        )

    except Exception:
        # Update run status to failed
        run_state = db.get_run(run_id)
        if run_state:
            run_state.status = RunStatus.FAILED
            db.update_run(run_state)
        raise
    finally:
        # Clean up active run
        _active_runs.pop(run_id, None)


# Maximum time (seconds) a pipeline thread will wait at a HITL gate before
# rejecting the run — prevents orphaned background threads from blocking forever.
HITL_TIMEOUT_SECONDS = 3600


def _wait_for_hitl(run_id: str, gate: str, auto_approve: bool) -> dict:
    """Wait for HITL approval at a gate.

    In auto mode, approves immediately.
    In manual mode, updates DB status and polls for the API call, up to
    HITL_TIMEOUT_SECONDS. On timeout the gate is treated as rejected so the
    run fails cleanly instead of hanging a background thread indefinitely.
    """
    if auto_approve:
        return {"action": "approve", "feedback": None, "auto": True}

    # Update run status to awaiting HITL
    run_state = db.get_run(run_id)
    if run_state:
        run_state.status = RunStatus.AWAITING_HITL
        db.update_run(run_state)

    # Poll for HITL response (in a real production system, this would use
    # proper async signaling; for this build, polling is acceptable)
    import time
    deadline = time.monotonic() + HITL_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if run_id in _active_runs:
            hitl_events = _active_runs[run_id].get("hitl_events", {})
            if gate in hitl_events:
                return hitl_events[gate]
        time.sleep(1.0)

    return {
        "action": "reject",
        "feedback": f"HITL gate '{gate}' timed out after {HITL_TIMEOUT_SECONDS}s with no human response",
        "auto": False,
    }
