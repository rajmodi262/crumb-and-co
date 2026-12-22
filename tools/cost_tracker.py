"""Zero-cost budget tracker — enforces ₹0 spend policy.

budget_cap_inr = 0. check_budget() blocks ANY call with estimated_cost > 0
unconditionally. There is no "spend up to the cap" branch — only "always fall
back to the free/local tool."
"""

import csv
import os
import threading
from datetime import datetime, timezone
from pathlib import Path


class BudgetExceeded(Exception):
    """Raised when any non-zero cost is attempted."""
    pass


_LOCK = threading.Lock()
_DEFAULT_OUTPUTS_DIR = Path(__file__).resolve().parent.parent / "outputs"


def _ensure_outputs_dir() -> Path:
    """Resolve the outputs directory (CRUMB_OUTPUTS_DIR overrides — used by
    tests so the suite never resets the production spend log)."""
    outputs_dir = Path(os.environ.get("CRUMB_OUTPUTS_DIR", str(_DEFAULT_OUTPUTS_DIR)))
    outputs_dir.mkdir(parents=True, exist_ok=True)
    return outputs_dir


def _spend_log_path() -> Path:
    return _ensure_outputs_dir() / "spend_log.csv"


def _ensure_csv_header() -> None:
    """Create the CSV file with header if it doesn't exist."""
    path = _spend_log_path()
    if not path.exists():
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "tool", "purpose", "cost_inr", "running_total_inr"])


def record(tool_name: str, purpose: str, cost_inr: float = 0.0) -> float:
    """Record a tool usage with its cost. cost_inr must be 0 for every real row.

    Returns the running total (which must always be 0.0).
    """
    _ensure_csv_header()
    path = _spend_log_path()

    with _LOCK:
        # Read current total
        running_total = get_total_spend() + cost_inr

        with open(path, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                datetime.now(timezone.utc).isoformat(),
                tool_name,
                purpose,
                f"{cost_inr:.2f}",
                f"{running_total:.2f}",
            ])

    return running_total


def check_budget(estimated_cost: float) -> None:
    """Block any call with estimated_cost > 0. No exceptions.

    Raises BudgetExceeded so the caller can switch to the free fallback.
    """
    if estimated_cost > 0:
        raise BudgetExceeded(
            f"Zero-cost policy enforced: estimated_cost={estimated_cost} INR > 0. "
            f"Switch to free/local fallback tool."
        )


def get_total_spend() -> float:
    """Read spend_log.csv and return the sum of all cost_inr values."""
    path = _spend_log_path()
    if not path.exists():
        return 0.0

    total = 0.0
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                total += float(row.get("cost_inr", 0))
            except (ValueError, TypeError):
                continue
    return total


def assert_zero_spend() -> None:
    """End-of-run assertion: total spend must be exactly 0. Fail loudly if not."""
    total = get_total_spend()
    assert total == 0.0, (
        f"SPEND VIOLATION: Total spend is ₹{total:.2f}, expected ₹0.00. "
        f"Check spend_log.csv for non-zero entries."
    )


def reset_spend_log() -> None:
    """Reset the spend log — used in tests."""
    path = _spend_log_path()
    if path.exists():
        path.unlink()
    _ensure_csv_header()
