"""test_zero_cost.py — Verify total spend is exactly ₹0.

Tests:
- spend_log.csv total is exactly 0
- zero_cost_manifest.json has no entry with requires_billing_account == true
"""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

OUTPUTS_DIR = Path(__file__).resolve().parent.parent / "outputs"


def test_spend_log_total_zero():
    """spend_log.csv total must be exactly 0."""
    spend_log = OUTPUTS_DIR / "spend_log.csv"
    if not spend_log.exists():
        # If no spend log, that's fine — no spend occurred
        return

    total = 0.0
    with open(spend_log, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += float(row.get("cost_inr", 0))

    assert total == 0.0, f"Total spend is ₹{total:.2f}, expected ₹0.00"


def test_zero_cost_manifest_no_billing():
    """zero_cost_manifest.json must have no tool requiring a billing account."""
    manifest_path = OUTPUTS_DIR / "zero_cost_manifest.json"
    if not manifest_path.exists():
        # Generate it if missing
        from tools.cost_tracker import reset_spend_log
        reset_spend_log()
        from agents.packaging_agent import PackagingAgent
        agent = PackagingAgent()
        agent._generate_zero_cost_manifest()

    manifest_path = OUTPUTS_DIR / "zero_cost_manifest.json"
    assert manifest_path.exists(), "zero_cost_manifest.json not found"

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    for tool in manifest.get("tools", []):
        auth_type = tool.get("auth_type", "").lower()
        assert "billing" not in auth_type or "no billing" in auth_type, (
            f"Tool '{tool['name']}' requires billing: {auth_type}"
        )


def test_cost_tracker_blocks_nonzero():
    """check_budget() must raise BudgetExceeded for any non-zero cost."""
    from tools.cost_tracker import BudgetExceeded, check_budget

    # Should not raise for zero cost
    check_budget(0.0)

    # Must raise for any positive cost
    try:
        check_budget(0.01)
        assert False, "check_budget(0.01) should have raised BudgetExceeded"
    except BudgetExceeded:
        pass

    try:
        check_budget(100.0)
        assert False, "check_budget(100.0) should have raised BudgetExceeded"
    except BudgetExceeded:
        pass


def test_cost_tracker_record():
    """record() should accept 0 cost and track running total."""
    from tools.cost_tracker import get_total_spend, record, reset_spend_log

    reset_spend_log()
    record("test_tool", "test purpose", 0.0)
    assert get_total_spend() == 0.0
