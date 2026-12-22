"""Structured trace logger — writes JSON lines to logs/trace.jsonl.

Every agent action, tool call, retry, and fallback event is logged here.
The SSE endpoint tails this file to stream live updates to the frontend.
"""

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_LOCK = threading.Lock()
_DEFAULT_LOG_DIR = Path(__file__).resolve().parent.parent / "logs"


def _ensure_log_dir() -> Path:
    """Resolve the log directory (CRUMB_LOG_DIR overrides — used by tests
    so the suite never truncates production trace/run logs)."""
    log_dir = Path(os.environ.get("CRUMB_LOG_DIR", str(_DEFAULT_LOG_DIR)))
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


def log_event(
    run_id: str,
    agent: str,
    action: str,
    input_summary: str = "",
    output_summary: str = "",
    status: str = "success",
    attempt: int = 1,
    cost_inr: float = 0.0,
    duration_ms: int = 0,
    extra: Optional[dict] = None,
) -> dict:
    """Append a single structured trace event to logs/trace.jsonl.

    Returns the event dict for convenience (e.g. for tests).
    """
    event = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "run_id": run_id,
        "agent": agent,
        "action": action,
        "input_summary": input_summary[:500] if input_summary else "",
        "output_summary": output_summary[:500] if output_summary else "",
        "status": status,
        "attempt": attempt,
        "cost_inr": cost_inr,
        "duration_ms": duration_ms,
    }
    if extra:
        event["extra"] = extra

    log_dir = _ensure_log_dir()
    trace_path = log_dir / "trace.jsonl"

    with _LOCK:
        with open(trace_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    return event


def log_to_run_log(message: str, level: str = "INFO") -> None:
    """Append a human-readable line to logs/run.log."""
    log_dir = _ensure_log_dir()
    run_log_path = log_dir / "run.log"
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with _LOCK:
        with open(run_log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] [{level}] {message}\n")


def read_trace_events(run_id: Optional[str] = None) -> list[dict]:
    """Read all trace events, optionally filtered by run_id."""
    trace_path = _ensure_log_dir() / "trace.jsonl"
    if not trace_path.exists():
        return []
    events = []
    with open(trace_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                if run_id is None or event.get("run_id") == run_id:
                    events.append(event)
            except json.JSONDecodeError:
                continue
    return events


def clear_trace() -> None:
    """Clear the trace file — used in tests."""
    trace_path = _ensure_log_dir() / "trace.jsonl"
    if trace_path.exists():
        trace_path.write_text("")
