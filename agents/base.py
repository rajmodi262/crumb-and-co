"""Base agent class — shared infrastructure for all agents.

Provides: name, run(input) → output, trace logging, cost tracking, retry wrapping.
"""

import json
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from tools.cost_tracker import record
from tools.trace_logger import log_event


class BaseAgent(ABC):
    """Abstract base class for all pipeline agents."""

    def __init__(self, name: str, run_id: str = "", offline: bool = False):
        self.name = name
        self.run_id = run_id
        self.offline = offline
        self._project_root = Path(__file__).resolve().parent.parent

    @abstractmethod
    def execute(self, input_data: Any) -> Any:
        """Core agent logic — override in subclasses.

        Args:
            input_data: Agent-specific input (matches Section 6 schema)

        Returns:
            Agent-specific output (matches Section 6 schema)
        """
        pass

    def run(self, input_data: Any) -> Any:
        """Execute the agent with full observability wrapper.

        Handles: logging, timing, cost tracking, error handling.
        Subclasses should NOT override this — override execute() instead.
        """
        start_ms = int(time.time() * 1000)

        log_event(
            run_id=self.run_id,
            agent=self.name,
            action="start",
            input_summary=self._summarize(input_data),
            status="success",
        )

        try:
            result = self.execute(input_data)
            duration_ms = int(time.time() * 1000) - start_ms

            log_event(
                run_id=self.run_id,
                agent=self.name,
                action="complete",
                output_summary=self._summarize(result),
                status="success",
                duration_ms=duration_ms,
                cost_inr=0.0,
            )

            record(self.name, "agent_execution", 0.0)
            return result

        except Exception as e:
            duration_ms = int(time.time() * 1000) - start_ms
            log_event(
                run_id=self.run_id,
                agent=self.name,
                action="error",
                output_summary=f"Error: {str(e)[:300]}",
                status="fail",
                duration_ms=duration_ms,
            )
            raise

    def _summarize(self, data: Any, max_len: int = 300) -> str:
        """Create a brief summary of data for logging."""
        if data is None:
            return "None"
        if isinstance(data, str):
            return data[:max_len]
        if isinstance(data, dict):
            keys = list(data.keys())[:10]
            return f"dict with keys: {keys}"
        if isinstance(data, list):
            return f"list with {len(data)} items"
        return str(data)[:max_len]

    def _load_json(self, path: str) -> dict:
        """Load a JSON file relative to project root."""
        full_path = self._project_root / path
        if full_path.exists():
            with open(full_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _save_json(self, path: str, data: Any) -> None:
        """Save data as JSON relative to project root."""
        full_path = self._project_root / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def _save_text(self, path: str, text: str) -> None:
        """Save text to a file relative to project root."""
        full_path = self._project_root / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(text)
