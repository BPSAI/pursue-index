"""Fast-failure backoff policy for the Wayback save loop."""

from __future__ import annotations

FAST_FAILURE_SECONDS = 10
BACKOFF_START_SECONDS = 30
BACKOFF_MAX_SECONDS = 240
MAX_CONSECUTIVE_FAST_FAILURES = 5
MAX_CONSECUTIVE_FAILURES = 5


def backoff_seconds(consecutive_fast_failures: int) -> float:
    """Backoff after the k-th consecutive fast failure: 30, 60, 120, 240, capped."""
    k = max(consecutive_fast_failures, 1)
    return min(BACKOFF_START_SECONDS * 2 ** (k - 1), BACKOFF_MAX_SECONDS)


def early_stop_warning(skipped: int, planned: int) -> str:
    return (
        "::warning::wayback-save: stopped early after "
        f"{MAX_CONSECUTIVE_FAST_FAILURES} consecutive fast failures "
        f"(likely rate-limited); {skipped} of {planned} planned URLs not attempted"
    )


def any_failure_stop_warning(skipped: int, planned: int) -> str:
    return (
        "::warning::wayback-save: stopped early after "
        f"{MAX_CONSECUTIVE_FAILURES} consecutive failures; "
        f"{skipped} of {planned} planned URLs not attempted"
    )


def stop_warning(fast_streak: int, fail_streak: int, skipped: int, planned: int) -> str | None:
    """The early-stop warning when a streak limit is hit, else None."""
    if fast_streak >= MAX_CONSECUTIVE_FAST_FAILURES:
        return early_stop_warning(skipped, planned)
    if fail_streak >= MAX_CONSECUTIVE_FAILURES:
        return any_failure_stop_warning(skipped, planned)
    return None
