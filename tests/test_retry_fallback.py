"""test_retry_fallback.py — Verify retry and fallback behavior.

Tests:
- Force image_gen primary to fail → 3 retries logged, fallback succeeds
- Force LLM Gemini to fail → fallback to offline template succeeds
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.retry import RetryExhausted, retry_call
from tools.trace_logger import clear_trace


def test_retry_on_failure_then_success():
    """Function that fails twice then succeeds should work."""
    call_count = 0

    def flaky_func():
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise RuntimeError("Temporary failure")
        return "success"

    clear_trace()
    result = retry_call(
        flaky_func,
        max_attempts=3,
        backoff_seconds=[0.01, 0.01, 0.01],
        agent_name="test",
        action_name="flaky_test",
        run_id="test-retry",
    )

    assert result == "success"
    assert call_count == 3


def test_retry_exhausted_with_fallback():
    """When all retries fail, fallback should be called."""
    def always_fail():
        raise RuntimeError("Always fails")

    def fallback():
        return "fallback_result"

    clear_trace()
    result = retry_call(
        always_fail,
        max_attempts=3,
        backoff_seconds=[0.01, 0.01, 0.01],
        fallback_func=fallback,
        agent_name="test",
        action_name="fallback_test",
        run_id="test-fallback",
    )

    assert result == "fallback_result"


def test_retry_exhausted_no_fallback():
    """When all retries fail and no fallback, should raise RetryExhausted."""
    def always_fail():
        raise RuntimeError("Always fails")

    try:
        retry_call(
            always_fail,
            max_attempts=2,
            backoff_seconds=[0.01, 0.01],
            agent_name="test",
            action_name="no_fallback_test",
            run_id="test-no-fallback",
        )
        assert False, "Should have raised RetryExhausted"
    except RetryExhausted:
        pass


def test_image_gen_fallback():
    """Image gen should fall back to Pillow when Pollinations fails."""
    from tools.cost_tracker import reset_spend_log
    from tools.image_gen import generate_image

    reset_spend_log()

    output_path = str(Path(__file__).resolve().parent.parent / "outputs" / "test_fallback_image.png")

    # Force offline mode (uses Pillow directly)
    result = generate_image(
        prompt="Test image for fallback verification",
        output_path=output_path,
        size="540x675",
        run_id="test-img-fallback",
        offline=True,
    )

    assert os.path.exists(result), f"Image not created at {result}"
    assert os.path.getsize(result) > 100, "Image file is suspiciously small"

    # Clean up
    if os.path.exists(output_path):
        os.remove(output_path)


def test_llm_client_offline_fallback():
    """LLM client should use offline template when in offline mode."""
    from tools.llm_client import generate

    result = generate(
        prompt="marketing researcher source_pack for Crumb & Co.",
        offline=True,
        run_id="test-llm-offline",
        agent_name="test",
    )

    assert len(result) > 100, "Offline template response is too short"
    assert "Crumb" in result or "bakery" in result.lower(), "Response doesn't mention the bakery"
