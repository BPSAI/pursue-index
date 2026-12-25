"""The Anthropic client shared by the per-page stages (OCR and clean).

Both stages keep many requests in flight, so both need to wait out a throttle
rather than fail a page, and both should show how close a run is to its limits.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from pursue_index import get_logger
from pursue_index.anthropic_retry import call_with_retries

log = get_logger(__name__)

# Given a function that sends one request, sends it and returns the response.
Attempt = Callable[[Callable[[], Any]], Any]

# The response arrives only once the whole page is written, so this has to cover
# the longest one. An OCR page takes about 14 s; one that fills its 8,192 output
# tokens still fits at 35 tokens per second. The SDK's default is 600 s.
READ_TIMEOUT_S = 240.0
CONNECT_TIMEOUT_S = 5.0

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


class _Messages:
    """``messages`` of the page client: ``create`` under the page retry policy."""

    def __init__(self, sdk_client: Any, attempt: Attempt) -> None:
        self._sdk_client = sdk_client
        self._attempt = attempt

    def create(self, **request: Any) -> Any:
        import anthropic

        from pursue_index.config.credentials import refusing_unsigned_profile

        def send() -> Any:
            # A profile whose token is missing or expired fails here, not when
            # the client was built; that refusal is not retryable.
            return refusing_unsigned_profile(
                lambda: self._sdk_client.messages.create(**request)
            )

        return call_with_retries(
            lambda: self._attempt(send),
            retryable=(anthropic.APIStatusError, anthropic.APIConnectionError),
        )


class PageClient:
    """The part of the SDK client the page stages use."""

    def __init__(self, sdk_client: Any, attempt: Attempt = lambda send: send()) -> None:
        self._sdk_client = sdk_client
        self.messages = _Messages(sdk_client, attempt)

    def through(self, attempt: Attempt) -> PageClient:
        """The same client with every request, retries included, sent by
        ``attempt``. An exception of its own is not retried."""
        return PageClient(self._sdk_client, attempt)


def build_page_client() -> PageClient:
    """Construct the client. Lazy-imports the SDK (an optional extra).

    Signs in with a named profile, else a key. Raises
    ``MissingAnthropicCredentialError`` before touching the SDK when neither is
    configured (given none, the SDK would look for credentials itself), and when
    the named profile is not signed in.
    """
    from pursue_index.config.credentials import anthropic_client_kwargs, build_anthropic_client

    anthropic_client_kwargs()  # refuse before the SDK is imported

    import anthropic

    return PageClient(build_anthropic_client(
        anthropic.Anthropic,
        max_retries=0,  # ``anthropic_retry`` does the retrying
        timeout=anthropic.Timeout(READ_TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
        http_client=anthropic.DefaultHttpxClient(
            event_hooks={"response": [RateLimitLogger()]}
        ),
    ))
