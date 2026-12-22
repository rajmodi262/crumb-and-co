"""SSE (Server-Sent Events) stream — tails logs/trace.jsonl in real time.

Streams new trace events to the frontend's /run screen as they're written.
This is a real HTTP stream, not a polling loop.
"""

import asyncio
import json
from pathlib import Path
from typing import AsyncGenerator, Optional

TRACE_PATH = Path(__file__).resolve().parent.parent / "logs" / "trace.jsonl"


async def tail_trace(
    run_id: Optional[str] = None,
    poll_interval: float = 0.5,
) -> AsyncGenerator[str, None]:
    """Async generator that yields new trace.jsonl lines as SSE events.

    Tails the file and yields new lines as they appear.
    Filters by run_id if provided.
    """
    # Ensure log directory exists
    TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Start from end of file if it exists
    last_position = 0
    if TRACE_PATH.exists():
        last_position = TRACE_PATH.stat().st_size

    while True:
        try:
            if TRACE_PATH.exists():
                current_size = TRACE_PATH.stat().st_size
                if current_size > last_position:
                    with open(TRACE_PATH, "r", encoding="utf-8") as f:
                        f.seek(last_position)
                        new_lines = f.readlines()
                        last_position = f.tell()

                    for line in new_lines:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            event = json.loads(line)
                            if run_id and event.get("run_id") != run_id:
                                continue
                            yield f"data: {json.dumps(event)}\n\n"
                        except json.JSONDecodeError:
                            continue
                elif current_size < last_position:
                    # File was truncated/reset — start from beginning
                    last_position = 0
                    continue

            # Send keepalive
            yield ": keepalive\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

        await asyncio.sleep(poll_interval)


async def get_recent_events(
    run_id: Optional[str] = None,
    limit: int = 100,
) -> list[dict]:
    """Get the most recent trace events (non-streaming)."""
    if not TRACE_PATH.exists():
        return []

    events = []
    with open(TRACE_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                if run_id and event.get("run_id") != run_id:
                    continue
                events.append(event)
            except json.JSONDecodeError:
                continue

    return events[-limit:]
