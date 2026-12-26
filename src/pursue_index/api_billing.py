"""Whether a failed Anthropic request was billed, and a meter for the ones that were.

The rule for every paid stage: a request that reached the API counts at its
real usage, or at its worst case when the usage is unknown. A request that
failed has no usage to read, so it counts at its worst case unless the API
turned it away before doing any work:

* throttled (429, 529);
* its key or model refused (401, 403, 404);
* too large to accept (413);
* invalid (a 400 that is not a content-filter block), which includes an empty
  credit balance;
* never connected, so never sent;
* refused before sending, an error marked ``never_sent`` (a credential that
  could not sign in).

A content-filter block is the exception among 400s. The model ran before the
filter stopped its output, so the block counts at the worst case until a real
bill shows it is free.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

_THROTTLE_STATUSES = frozenset({429, 529})
_UNREAD_STATUSES = frozenset({400, 401, 403, 404, 413})

# The API has named a filter block both ways; the messages have said either.
_FILTER_TYPES = frozenset({"content_filter", "content_filtered"})
_FILTER_MARKERS = ("content filtering", "content_filter", "output blocked")


def is_throttle(exc: Any) -> bool:
    """True if the API turned the request away without doing any work."""
    return getattr(exc, "status_code", None) in _THROTTLE_STATUSES


def is_content_filter(exc: Any) -> bool:
    """True if ``exc`` is a content-filter block, known by its body, not one status.

    The body's error ``type`` decides at any status. Failing that, the filter's
    wording in the body's message or the exception's text decides, unless the
    status is a server error: a 5xx whose text echoes the request is not a block.
    """
    body = getattr(exc, "body", None)
    error = body.get("error") if isinstance(body, dict) else None
    text = str(exc).lower()
    if isinstance(error, dict):
        kind = error.get("type")
        if isinstance(kind, str) and kind.lower() in _FILTER_TYPES:
            return True
        message = error.get("message")
        if isinstance(message, str):
            text += " " + message.lower()
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and status >= 500:
        return False
    return any(marker in text for marker in _FILTER_MARKERS)


def _never_connected(exc: BaseException) -> bool:
    import httpx

    cause = exc.__cause__ or exc.__context__
    return isinstance(cause, httpx.ConnectError)


def was_unread(exc: Any) -> bool:
    """True if the request was turned away before any work, so was not billed."""
    if getattr(exc, "never_sent", False) is True:
        return True
    if is_content_filter(exc):
        return False
    status = getattr(exc, "status_code", None)
    if status is None:
        return isinstance(exc, BaseException) and _never_connected(exc)
    return status in _THROTTLE_STATUSES or status in _UNREAD_STATUSES


def require_cap(usd: float, what: str) -> float:
    """``usd`` if it is a finite amount above zero; else ``ValueError``.

    A NaN cap never compares as reached and nothing passes an infinite one, so
    a spend limit built on either would never stop a run.
    """
    if not isinstance(usd, int | float) or not math.isfinite(usd) or usd <= 0:
        raise ValueError(f"{what} must be a finite amount in USD above zero; got {usd!r}")
    return float(usd)


class CheckedCap:
    """Base for a dataclass whose ``cap_usd`` field is its spend cap: the cap
    is refused at construction unless it is finite and above zero."""

    cap_usd: float

    def __post_init__(self) -> None:
        require_cap(self.cap_usd, f"the {type(self).__name__} cap")


class AttemptMeter:
    """What one item's failed requests cost: each counts at ``worst_usd``,
    unless it was turned away unread.

    Pass it as the attempt of a ``PageClient`` (``client.through(meter)``), so
    every request the retry policy sends goes through it. The request that
    answers is priced by the caller from its usage; this counts the ones that
    raised, which have none.
    """

    def __init__(self, worst_usd: float) -> None:
        self.worst_usd = require_cap(worst_usd, "an attempt's worst case")
        self.failed_usd = 0.0
        self.sent = 0

    def __call__(self, send: Callable[[], Any]) -> Any:
        self.sent += 1
        try:
            return send()
        except Exception as exc:
            if not was_unread(exc):
                self.failed_usd += self.worst_usd
            raise


def answer_cost_usd(priced_usd: float, worst_usd: float) -> float:
    """What an answer cost: its priced usage, or the worst case when the
    usage was missing or reported nothing."""
    return priced_usd if priced_usd > 0 else worst_usd
