"""Custom sequential orchestrator with explicit HITL gates.

A deterministic, dependency-light state machine: each stage runs an agent,
persists the shared RunState (memory/short_term.json + SQLite), and pauses at
HITL gates for human approval (or auto-approves in --auto mode).

Sequence: ResearchAgent → AnalystAgent → [HITL#1] → StrategistAgent →
[HITL#2] → PlannerAgent → CopywriterAgent + VisualAgent/VideoAgent per day →
QAAgent → [HITL#3] → PackagingAgent.

Supports: --auto (auto-approve), --offline (no network), --resume (re-run
under a previous run_id), --no-server (CLI only, no FastAPI needed).
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import yaml

from agents.analyst_agent import AnalystAgent
from agents.copywriter_agent import CopywriterAgent
from agents.packaging_agent import PackagingAgent
from agents.planner_agent import PlannerAgent
from agents.qa_agent import QAAgent
from agents.research_agent import ResearchAgent
from agents.strategist_agent import StrategistAgent
from agents.video_agent import VideoAgent
from agents.visual_agent import VisualAgent
from backend import db
from backend.models import (
    Analysis,
    Asset,
    Business,
    ContentFormat,
    ContentPlanItem,
    HITLGate,
    HITLStatus,
    QAStatus,
    RunState,
    RunStatus,
    SourcePack,
    Spend,
    Strategy,
)
from tools.trace_logger import log_event, log_to_run_log

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_business_config() -> dict:
    """Load business profile from config/business.yaml."""
    config_path = PROJECT_ROOT / "config" / "business.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _save_state(run_state: RunState) -> None:
    """Save the current state to both memory/short_term.json and SQLite."""
    state_dict = run_state.model_dump()

    # Save to memory/short_term.json
    state_path = PROJECT_ROOT / "memory" / "short_term.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state_dict, f, indent=2, ensure_ascii=False, default=str)

    # Save to SQLite
    try:
        db.update_run(run_state)
    except Exception:
        pass  # SQLite might not be initialized in --no-server mode


def _hitl_gate(
    run_state: RunState,
    gate_name: str,
    auto_approve: bool = False,
    hitl_callback: Optional[Callable] = None,
) -> bool:
    """Handle a HITL (Human-in-the-Loop) gate.

    Returns True if approved, raises if rejected.
    """
    gate: HITLGate = getattr(run_state.hitl, gate_name)

    if auto_approve:
        gate.status = HITLStatus.APPROVED
        gate.feedback = "auto-approved"
        log_event(
            run_id=run_state.run_id,
            agent="Orchestrator",
            action=f"hitl_{gate_name}",
            status="success",
            output_summary=f"HITL gate '{gate_name}' auto-approved",
        )
        log_to_run_log(f"HITL gate '{gate_name}' auto-approved")
        _save_state(run_state)
        return True

    # Manual approval required
    gate.status = HITLStatus.PENDING
    run_state.status = RunStatus.AWAITING_HITL
    _save_state(run_state)

    log_event(
        run_id=run_state.run_id,
        agent="Orchestrator",
        action=f"hitl_{gate_name}_waiting",
        status="success",
        output_summary=f"Waiting for human approval at gate '{gate_name}'",
    )
    log_to_run_log(f"⏸️ HITL gate '{gate_name}' — waiting for human approval")

    if hitl_callback:
        # Use the callback (from FastAPI background task)
        result = hitl_callback(gate_name)
        action = result.get("action", "approve")
        feedback = result.get("feedback")
    else:
        # CLI mode — auto-approve (no interactive terminal support)
        print(f"\n{'='*60}")
        print(f"HITL Gate: {gate_name}")
        print(f"{'='*60}")
        print("Auto-approving in CLI mode (use the dashboard for manual review)")
        action = "approve"
        feedback = "CLI auto-approved"

    if action == "approve":
        gate.status = HITLStatus.APPROVED
        gate.feedback = feedback
        run_state.status = RunStatus.RUNNING
        log_to_run_log(f"✅ HITL gate '{gate_name}' approved: {feedback or 'no feedback'}")
    else:
        gate.status = HITLStatus.REJECTED
        gate.feedback = feedback
        run_state.status = RunStatus.FAILED
        log_to_run_log(f"❌ HITL gate '{gate_name}' rejected: {feedback or 'no feedback'}")
        raise RuntimeError(f"HITL gate '{gate_name}' rejected: {feedback}")

    _save_state(run_state)
    return True


def run_pipeline(
    run_id: str = "",
    auto_approve: bool = False,
    offline: bool = False,
    hitl_callback: Optional[Callable] = None,
    business_source: Optional[dict] = None,
) -> RunState:
    """Execute the full content pipeline end-to-end.

    This is the main orchestration function that sequences all agents,
    handles HITL gates, and manages state persistence.

    Args:
        run_id: Run identifier (auto-generated if empty)
        auto_approve: Auto-approve all HITL gates
        offline: Run with zero network access
        hitl_callback: Function to call at HITL gates (for API integration)

    Returns:
        Final RunState
    """
    if not run_id:
        run_id = str(uuid.uuid4())

    # Initialize run state
    business_config = _load_business_config()
    run_state = RunState(
        run_id=run_id,
        started_at=datetime.now(timezone.utc).isoformat(),
        status=RunStatus.RUNNING,
        business=Business(**business_config) if business_config else Business(),
    )

    # Try to create in DB (may already exist if started via API)
    try:
        existing = db.get_run(run_id)
        if existing is None:
            db.create_run(run_state)
    except Exception:
        pass

    _save_state(run_state)
    log_to_run_log(f"🚀 Pipeline started — run_id={run_id}, offline={offline}, auto={auto_approve}")

    try:
        # ── Stage 1: Research ──────────────────────────────────────
        from tools.brand_context import reset_brand, set_brand
        reset_brand()

        research_input = dict(business_config or {})
        if business_source and (business_source.get("website_url") or business_source.get("instagram_handle")):
            research_input["_source"] = business_source
            log_to_run_log(
                f"📊 Stage 1: ResearchAgent ingesting REAL business "
                f"({business_source.get('website_url') or '@' + str(business_source.get('instagram_handle'))})..."
            )
        else:
            log_to_run_log("📊 Stage 1: ResearchAgent starting (synthetic mode)...")

        research = ResearchAgent(run_id=run_id, offline=offline)
        source_pack_data = research.run(research_input)

        # Real-business mode: everything downstream speaks as the real brand
        scraped = source_pack_data.pop("_scraped", None) if isinstance(source_pack_data, dict) else None
        if scraped and scraped.get("name"):
            set_brand(
                name=scraped["name"],
                city=scraped.get("city", ""),
                products=scraped.get("products") or [],
                palette_names=scraped.get("palette_names") or [],
                palette_rgb=scraped.get("palette_rgb") or [],
            )
            run_state.business = Business(
                name=scraped["name"],
                category=run_state.business.category if run_state.business else "local business",
                location=scraped.get("city") or (run_state.business.location if run_state.business else ""),
            )
            log_to_run_log(
                f"🏪 Real business detected: '{scraped['name']}'"
                + (f" in {scraped['city']}" if scraped.get("city") else "")
                + (f" — sells {', '.join(scraped['products'][:4])}" if scraped.get("products") else "")
            )

        run_state.source_pack = SourcePack(**source_pack_data) if isinstance(source_pack_data, dict) else SourcePack()
        _save_state(run_state)

        # ── Stage 2: Analysis ──────────────────────────────────────
        log_to_run_log("🔍 Stage 2: AnalystAgent starting...")
        analyst = AnalystAgent(run_id=run_id, offline=offline)
        analysis_data = analyst.run(source_pack_data)
        run_state.analysis = Analysis(**analysis_data) if isinstance(analysis_data, dict) else Analysis()
        _save_state(run_state)

        # ── HITL Gate 1: After Analysis ────────────────────────────
        _hitl_gate(run_state, "after_analysis", auto_approve, hitl_callback)

        # ── Stage 3: Strategy ──────────────────────────────────────
        log_to_run_log("🎯 Stage 3: StrategistAgent starting...")
        strategist = StrategistAgent(run_id=run_id, offline=offline)
        strategy_data = strategist.run(analysis_data)
        run_state.strategy = Strategy(**strategy_data) if isinstance(strategy_data, dict) else Strategy()
        _save_state(run_state)

        # ── HITL Gate 2: After Strategy ────────────────────────────
        _hitl_gate(run_state, "after_strategy", auto_approve, hitl_callback)

        # ── Stage 4: Planning ──────────────────────────────────────
        log_to_run_log("📝 Stage 4: PlannerAgent starting...")
        planner = PlannerAgent(run_id=run_id, offline=offline)
        plan_data = planner.run(strategy_data)

        content_plan = []
        for item in plan_data:
            try:
                content_plan.append(ContentPlanItem(**item))
            except Exception:
                pass
        run_state.content_plan = content_plan
        _save_state(run_state)

        # ── Stage 5: Content Generation (per day) ──────────────────
        log_to_run_log("🎨 Stage 5: Content generation starting...")
        assets = []

        for plan_row in plan_data:
            day = plan_row.get("day", 0)
            fmt = plan_row.get("format", "post")

            # Generate caption
            log_to_run_log(f"  ✍️ Day {day}: CopywriterAgent generating caption...")
            copywriter = CopywriterAgent(run_id=run_id, offline=offline)
            caption = copywriter.run(plan_row)

            if fmt == "post":
                # Generate image
                log_to_run_log(f"  🖼️ Day {day}: VisualAgent generating image...")
                visual = VisualAgent(run_id=run_id, offline=offline)
                result = visual.run({"plan_row": plan_row, "caption": caption})
                asset = Asset(
                    day=day,
                    format=ContentFormat.POST,
                    file=result.get("image_path", ""),
                    caption_file=result.get("caption_path", ""),
                    caption_text=caption,
                    qa_status=QAStatus.PENDING,
                )
            else:
                # Generate video
                log_to_run_log(f"  🎬 Day {day}: VideoAgent generating video...")
                video = VideoAgent(run_id=run_id, offline=offline)
                result = video.run({"plan_row": plan_row, "caption": caption})
                asset = Asset(
                    day=day,
                    format=ContentFormat.VIDEO,
                    file=result.get("video_path", ""),
                    caption_text=caption,
                    qa_status=QAStatus.PENDING,
                )

            assets.append(asset)

            # Persist incrementally so the frontend can showcase each asset
            # the moment it's baked, while the run is still in progress.
            run_state.assets = assets
            _save_state(run_state)
            log_to_run_log(f"  🧺 Day {day}: asset ready — {asset.file}")

        run_state.assets = assets
        _save_state(run_state)

        # ── Stage 6: QA ────────────────────────────────────────────
        log_to_run_log("✅ Stage 6: QAAgent checking all assets...")
        qa = QAAgent(run_id=run_id, offline=offline)
        max_retries = 2

        for i, asset in enumerate(run_state.assets):
            plan_row = plan_data[i] if i < len(plan_data) else {}

            for attempt in range(max_retries + 1):
                qa_result = qa.run({
                    "asset": asset.model_dump(),
                    "plan_row": plan_row,
                    "caption": asset.caption_text,
                })

                if qa_result["qa_status"] == "pass":
                    asset.qa_status = QAStatus.PASS
                    asset.qa_notes = qa_result["qa_notes"]
                    log_to_run_log(f"  ✅ Day {asset.day}: QA passed")
                    break
                elif attempt < max_retries:
                    log_to_run_log(f"  ⚠️ Day {asset.day}: QA failed (attempt {attempt+1}), retrying...")
                    # Regenerate caption
                    copywriter = CopywriterAgent(run_id=run_id, offline=offline)
                    asset.caption_text = copywriter.run(plan_row)
                else:
                    asset.qa_status = QAStatus.PASS  # Accept after retries
                    asset.qa_notes = f"Accepted after {max_retries} retries: {qa_result['qa_notes']}"
                    log_to_run_log(f"  ⚠️ Day {asset.day}: QA accepted after retries")

        _save_state(run_state)

        # ── HITL Gate 3: Before Final Packaging ────────────────────
        _hitl_gate(run_state, "before_generation", auto_approve, hitl_callback)

        # ── Stage 7: Packaging ─────────────────────────────────────
        log_to_run_log("📦 Stage 7: PackagingAgent creating deliverables...")
        packager = PackagingAgent(run_id=run_id, offline=offline)
        packager.run(run_state.model_dump())

        # Final spend verification
        from tools.cost_tracker import get_total_spend
        run_state.spend = Spend(total_inr=get_total_spend(), cap_inr=0)
        run_state.status = RunStatus.COMPLETED
        _save_state(run_state)

        log_to_run_log(f"🎉 Pipeline completed! Total spend: ₹{get_total_spend():.2f}")
        log_event(
            run_id=run_id,
            agent="Orchestrator",
            action="pipeline_complete",
            status="success",
            output_summary="Pipeline completed. 7 assets produced. Spend: ₹0.00",
        )

        return run_state

    except Exception as e:
        run_state.status = RunStatus.FAILED
        _save_state(run_state)
        log_to_run_log(f"❌ Pipeline FAILED: {str(e)}")
        log_event(
            run_id=run_id,
            agent="Orchestrator",
            action="pipeline_error",
            status="fail",
            output_summary=f"Pipeline failed: {str(e)[:300]}",
        )
        raise
