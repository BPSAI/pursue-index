"""Retry policy for one page's request to the Anthropic API.

The SDK has one retry count for every failure and waits as long as
``retry-after`` says. Neither suits a page run. A throttled request did no work,
so it is worth many retries. A timeout, a dropped connection or a server error
may hide an answer that was produced and billed, so each retry can pay for the
page again. And a wait of hours is better reported than slept through.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from email.utils import mktime_tz, parsedate_tz
from typing import Any

from pursue_index import get_logger

log = get_logger(__name__)

_THROTTLE_STATUSES = frozenset({429, 529})
_REJECTED_STATUSES = frozenset({401, 403, 404})
THROTTLE_RETRIES = 8
UNCERTAIN_RETRIES = 2

MAX_WAIT_S = 5 * 60
MAX_TOTAL_WAIT_S = 15 * 60

_FIRST_BACKOFF_S = 0.5
_MAX_BACKOFF_S = 8.0


class RetryWaitError(RuntimeError):
    """The API asked for a longer wait than a page is allowed."""


def is_throttle(exc: Any) -> bool:
    """True if the API turned the request away without doing any work."""
    return getattr(exc, "status_code", None) in _THROTTLE_STATUSES


def was_unread(exc: Any) -> bool:
    """True if the request was turned away before any work, so was not billed:
    throttled, or sent with a key or model the API does not accept."""
    return is_throttle(exc) or getattr(exc, "status_code", None) in _REJECTED_STATUSES


def _retries_for(exc: Any) -> int:
    """How many retries a failure of this kind gets. ``exc`` is an SDK error;
    one without a status is a timeout or a connection that failed."""
    status = getattr(exc, "status_code", None)
    if status is None:
        return UNCERTAIN_RETRIES
    if exc.response.headers.get("x-should-retry") == "false":
        return 0
    if is_throttle(exc):
        return THROTTLE_RETRIES
    return UNCERTAIN_RETRIES if status >= 500 or status in (408, 409) else 0


def _requested_wait(exc: Any) -> float | None:
    """Seconds asked for by ``retry-after-ms`` or ``retry-after``, if either
    can be read. The latter is a number of seconds or an HTTP date."""
    headers = getattr(getattr(exc, "response", None), "headers", {})
    for name, unit in (("retry-after-ms", 1000.0), ("retry-after", 1.0)):
        try:
            return float(headers[name]) / unit
        except (KeyError, ValueError):
            continue
    parsed = parsedate_tz(headers.get("retry-after", ""))
    return None if parsed is None else mktime_tz(parsed) - time.time()


def _wait_before_retry(exc: Any, retries_taken: int) -> float:
    requested = _requested_wait(exc)
    # Written so that a NaN counts as a request, which the limit then refuses.
    if requested is not None and not requested <= 0:
        return requested
    backoff = min(_FIRST_BACKOFF_S * 2.0**retries_taken, _MAX_BACKOFF_S)
    return backoff * (1 - 0.25 * random.random())


def _check_wait(wait_s: float, waited_s: float, exc: Any) -> None:
    """Raise instead of starting a wait that passes either limit."""
    what = f"HTTP {exc.status_code}" if hasattr(exc, "status_code") else type(exc).__name__
    if not wait_s <= MAX_WAIT_S:
        raise RetryWaitError(
            f"{what}: the API asked for a wait of {wait_s:.0f} s; "
            f"the longest single wait is {MAX_WAIT_S} s"
        ) from exc
    if waited_s + wait_s > MAX_TOTAL_WAIT_S:
        raise RetryWaitError(
            f"{what}: waiting again would bring this page to {waited_s + wait_s:.0f} s; "
            f"the limit for one page is {MAX_TOTAL_WAIT_S} s"
        ) from exc


def call_with_retries[Result](
    call: Callable[[], Result], retryable: tuple[type[Exception], ...]
) -> Result:
    """Return ``call()``, retrying the SDK errors in ``retryable``.

    Throttles and other failures are counted separately, so waiting out a
    throttle does not use up the retries for a dropped connection.
    """
    taken = {True: 0, False: 0}
    waited_s = 0.0
    while True:
        try:
            return call()
        except retryable as exc:
            throttled = is_throttle(exc)
            if taken[throttled] >= _retries_for(exc):
                raise
            wait_s = _wait_before_retry(exc, taken[throttled])
            _check_wait(wait_s, waited_s, exc)
            taken[throttled] += 1
            waited_s += wait_s
            log.warning(
                "anthropic.retry", error=type(exc).__name__,
                status=getattr(exc, "status_code", None),
                retry=taken[throttled], wait_s=round(wait_s, 1),
            )
        time.sleep(wait_s)
