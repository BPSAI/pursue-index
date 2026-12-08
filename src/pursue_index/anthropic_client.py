"""The Anthropic client shared by the per-page stages (OCR and clean).

Both stages keep many requests in flight, so both need to wait out a throttle
rather than fail a page, and both should show how close a run is to its limits.
"""

from __future__ import annotations

import threading
from typing import Any

from pursue_index import get_logger

log = get_logger(__name__)

# The SDK retries 429 and 529 itself and waits for ``retry-after`` when the
# response carries one. Its default of 2 retries is sized for single calls; a
# pool that reaches a per-minute limit needs to wait through more than that.
MAX_RETRIES = 8

# An explicit list, not a prefix match: a header added upstream later must not
# reach the logs until someone has checked what it identifies.
_HEADER_PREFIX = "anthropic-ratelimit-"
_LIMIT_HEADERS = tuple(
    f"{kind}-{field}"
    for kind in ("requests", "tokens", "input-tokens", "output-tokens")
    for field in ("limit", "remaining", "reset")
)


class RateLimitLogger:
    """Response hook: limits at debug on every response, at info once."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._announced = False

    def __call__(self, response: Any) -> None:
        limits = {
            name.replace("-", "_"): response.headers[_HEADER_PREFIX + name]
            for name in _LIMIT_HEADERS
            if _HEADER_PREFIX + name in response.headers
        }
        if not limits:
            return
        log.debug("anthropic.rate_limits", **limits)
        with self._lock:
            first, self._announced = not self._announced, True
        if first:
            log.info("anthropic.rate_limits.first", **limits)


def build_page_client() -> Any:
    """Construct the client. Lazy-imports the SDK (an optional extra)."""
    import anthropic  # type: ignore[import-not-found]

    from pursue_index.config.credentials import anthropic_api_key

    return anthropic.Anthropic(
        api_key=anthropic_api_key(),
        max_retries=MAX_RETRIES,
        http_client=anthropic.DefaultHttpxClient(
            event_hooks={"response": [RateLimitLogger()]}
        ),
    )
