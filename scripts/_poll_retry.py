"""Retry policy for a single upstream CSV fetch attempt.

Split out so ``poll_pursue.py`` stays under the 200-line warning
threshold (same rationale as ``_poll_gh_io.py``).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from curl_cffi.requests.exceptions import ConnectionError as TransportConnectionError
from curl_cffi.requests.exceptions import Timeout as TransportTimeout

# Retried once, after a short backoff, on a transport-level failure (no
# response ever came back) — never on an HTTP status the source returned
# (curl_cffi's ``HTTPError``, raised by ``raise_for_status()``), since
# that's a real answer, not a blip. One upstream outage of a few hours
# used to turn every 30-minute tick into its own Failed result and its
# own issue; absorbing a single transient drop here cuts that down.
RETRYABLE_TRANSPORT_ERRORS: tuple[type[BaseException], ...] = (
    TransportTimeout,
    TransportConnectionError,
)
RETRY_BACKOFF_SECONDS = 2.0


def fetch_with_one_retry[T](fetch: Callable[[], T]) -> T:
    """Call ``fetch()``; on a retryable transport error, sleep and call
    it once more. Any other exception — including a second retryable
    one — propagates to the caller.
    """
    try:
        return fetch()
    except RETRYABLE_TRANSPORT_ERRORS:
        time.sleep(RETRY_BACKOFF_SECONDS)
        return fetch()
