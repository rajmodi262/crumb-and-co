"""SQLite database for run history — stdlib sqlite3, zero install.

Provides a `runs` table with full state snapshots, giving the dashboard
real run *history*, not just the latest run. This is the "scalability" artifact.
"""

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from backend.models import RunListItem, RunState

_DB_PATH = Path(__file__).resolve().parent / "runs.sqlite3"
_LOCK = threading.Lock()


def _get_db_path() -> Path:
    return _DB_PATH


def _get_connection() -> sqlite3.Connection:
    """Get a thread-local SQLite connection."""
    conn = sqlite3.connect(str(_get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    """Initialize the database schema."""
    with _LOCK:
        conn = _get_connection()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                spend_total REAL NOT NULL DEFAULT 0.0,
                hitl_states TEXT DEFAULT '{}',
                state_snapshot TEXT DEFAULT '{}',
                updated_at TEXT
            )
        """)
        conn.commit()
        conn.close()


def create_run(run_state: RunState) -> str:
    """Insert a new run record. Returns the run_id."""
    with _LOCK:
        conn = _get_connection()
        conn.execute(
            """INSERT INTO runs (run_id, started_at, status, spend_total, hitl_states, state_snapshot, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                run_state.run_id,
                run_state.started_at,
                run_state.status.value,
                run_state.spend.total_inr,
                run_state.hitl.model_dump_json(),
                run_state.model_dump_json(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
        conn.close()
    return run_state.run_id


def get_run(run_id: str) -> Optional[RunState]:
    """Retrieve a run's full state snapshot."""
    conn = _get_connection()
    row = conn.execute("SELECT state_snapshot FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    conn.close()
    if row is None:
        return None
    try:
        return RunState.model_validate_json(row["state_snapshot"])
    except Exception:
        return None


def update_run(run_state: RunState) -> None:
    """Update an existing run record with new state."""
    with _LOCK:
        conn = _get_connection()
        conn.execute(
            """UPDATE runs SET status = ?, spend_total = ?, hitl_states = ?,
               state_snapshot = ?, updated_at = ? WHERE run_id = ?""",
            (
                run_state.status.value,
                run_state.spend.total_inr,
                run_state.hitl.model_dump_json(),
                run_state.model_dump_json(),
                datetime.now(timezone.utc).isoformat(),
                run_state.run_id,
            ),
        )
        conn.commit()
        conn.close()


def list_runs() -> list[RunListItem]:
    """List all runs, newest first."""
    conn = _get_connection()
    rows = conn.execute(
        "SELECT run_id, started_at, status, spend_total FROM runs ORDER BY started_at DESC"
    ).fetchall()
    conn.close()
    return [
        RunListItem(
            run_id=row["run_id"],
            started_at=row["started_at"],
            status=row["status"],
            spend_total=row["spend_total"],
        )
        for row in rows
    ]


def delete_run(run_id: str) -> bool:
    """Delete a run record. Returns True if a row was deleted."""
    with _LOCK:
        conn = _get_connection()
        cursor = conn.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
        conn.commit()
        deleted = cursor.rowcount > 0
        conn.close()
    return deleted


# Initialize the database on import
init_db()
