"""Retry wrapper with exponential backoff and fallback chain.

Wraps any callable with configurable retries (default 3 attempts, backoff 1s/2s/4s).
On final failure, triggers the fallback function if provided.
Every attempt is logged to trace.jsonl.
"""

import functools
import time
from typing import Any, Callable, Optional

from tools.trace_logger import log_event


class RetryExhausted(Exception):
    """All retry attempts failed and no fallback succeeded."""
    pass


def with_retry(
    func: Optional[Callable] = None,
    *,
    max_attempts: int = 3,
    backoff_seconds: Optional[list[float]] = None,
    fallback_func: Optional[Callable] = None,
    agent_name: str = "unknown",
    action_name: str = "unknown",
    run_id: str = "",
) -> Any:
    """Decorator/wrapper that retries a function with exponential backoff.

    Can be used as a decorator or called directly:
        # As decorator
        @with_retry(max_attempts=3, agent_name="VisualAgent")
        def generate_image(...): ...

        # As direct call
        result = retry_call(func, args, kwargs, max_attempts=3, fallback_func=local_gen)
    """
    if backoff_seconds is None:
        backoff_seconds = [1, 2, 4]

    if func is None:
        # Being used as a decorator factory
        def decorator(f: Callable) -> Callable:
            @functools.wraps(f)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                return _execute_with_retry(
                    f, args, kwargs,
                    max_attempts=max_attempts,
                    backoff_seconds=backoff_seconds,
                    fallback_func=fallback_func,
                    agent_name=agent_name,
                    action_name=action_name,
                    run_id=kwargs.get("run_id", run_id),
                )
            return wrapper
        return decorator
    else:
        # Being used as a direct call — shouldn't happen with this signature
        raise TypeError("Use retry_call() for direct invocation")


def retry_call(
    func: Callable,
    args: tuple = (),
    kwargs: Optional[dict] = None,
    *,
    max_attempts: int = 3,
    backoff_seconds: Optional[list[float]] = None,
    fallback_func: Optional[Callable] = None,
    agent_name: str = "unknown",
    action_name: str = "unknown",
    run_id: str = "",
) -> Any:
    """Execute a function with retry logic and optional fallback.

    This is the direct-call version for when you can't use the decorator.
    """
    if kwargs is None:
        kwargs = {}
    if backoff_seconds is None:
        backoff_seconds = [1, 2, 4]

    return _execute_with_retry(
        func, args, kwargs,
        max_attempts=max_attempts,
        backoff_seconds=backoff_seconds,
        fallback_func=fallback_func,
        agent_name=agent_name,
        action_name=action_name,
        run_id=run_id,
    )


def _execute_with_retry(
    func: Callable,
    args: tuple,
    kwargs: dict,
    max_attempts: int,
    backoff_seconds: list[float],
    fallback_func: Optional[Callable],
    agent_name: str,
    action_name: str,
    run_id: str,
) -> Any:
    """Internal retry execution engine."""
    last_error: Optional[Exception] = None

    for attempt in range(1, max_attempts + 1):
        start_ms = int(time.time() * 1000)
        try:
            result = func(*args, **kwargs)
            duration_ms = int(time.time() * 1000) - start_ms
            log_event(
                run_id=run_id,
                agent=agent_name,
                action=action_name,
                status="success" if attempt == 1 else "retry",
                attempt=attempt,
                duration_ms=duration_ms,
                output_summary=f"Succeeded on attempt {attempt}",
            )
            return result
        except Exception as e:
            duration_ms = int(time.time() * 1000) - start_ms
            last_error = e
            log_event(
                run_id=run_id,
                agent=agent_name,
                action=action_name,
                status="retry" if attempt < max_attempts else "fail",
                attempt=attempt,
                duration_ms=duration_ms,
                output_summary=f"Attempt {attempt} failed: {str(e)[:200]}",
            )
            if attempt < max_attempts:
                backoff_idx = min(attempt - 1, len(backoff_seconds) - 1)
                sleep_time = backoff_seconds[backoff_idx]
                time.sleep(sleep_time)

    # All attempts exhausted — try fallback
    if fallback_func is not None:
        start_ms = int(time.time() * 1000)
        try:
            result = fallback_func(*args, **kwargs)
            duration_ms = int(time.time() * 1000) - start_ms
            log_event(
                run_id=run_id,
                agent=agent_name,
                action=f"{action_name}_fallback",
                status="fallback",
                attempt=max_attempts + 1,
                duration_ms=duration_ms,
                output_summary="Fallback succeeded after primary exhausted",
            )
            return result
        except Exception as fallback_err:
            duration_ms = int(time.time() * 1000) - start_ms
            log_event(
                run_id=run_id,
                agent=agent_name,
                action=f"{action_name}_fallback",
                status="fail",
                attempt=max_attempts + 1,
                duration_ms=duration_ms,
                output_summary=f"Fallback also failed: {str(fallback_err)[:200]}",
            )
            raise RetryExhausted(
                f"All {max_attempts} attempts and fallback failed. "
                f"Last primary error: {last_error}. Fallback error: {fallback_err}"
            ) from fallback_err

    raise RetryExhausted(
        f"All {max_attempts} attempts failed, no fallback configured. "
        f"Last error: {last_error}"
    ) from last_error
