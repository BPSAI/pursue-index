"""Run-wide error classification and the consecutive-crash circuit breaker.

``is_run_wide`` tells a failure of the whole run (credentials, bucket, endpoint) from one
card's crash; ``CrashStreak`` holds crashed cards uncharged until a later success or the end
of the run charges them, and drops them when the run stops. Split out of ``_r2_run_state``
for size; imported by ``r2_archive_assets.py`` after its bootstrap.
"""

from __future__ import annotations

from _r2_run_state import RunState, _log_value

# Run-wide error classification and the consecutive-crash circuit breaker (see r2_archive_assets).
RUN_WIDE_CODES = frozenset(
    {"AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch", "NoSuchBucket", "ExpiredToken"}
)
RUN_WIDE_CLASSES = frozenset({"NoCredentialsError", "PartialCredentialsError", "EndpointConnectionError"})
CRASH_BREAKER = 3  # consecutive crashed cards that stop the run


def is_run_wide(exc: BaseException) -> bool:
    """True when ``exc`` is a failure of the whole run, not of one card.

    Matched by class name and error code so this imports without botocore.
    """
    name = type(exc).__name__
    if name in RUN_WIDE_CLASSES:
        return True
    if name == "ClientError":
        response = getattr(exc, "response", None)
        code = response.get("Error", {}).get("Code") if isinstance(response, dict) else None
        return code in RUN_WIDE_CODES
    return False


class CrashStreak:
    """Crashed cards not yet charged; a stop drops them, a later success or the end charges them."""

    def __init__(self) -> None:
        self.pending: list[str] = []

    def crashed(self, card_id: str, exc: Exception, state: RunState, drift_len: int) -> bool:
        """Log the crash, drop the card's drift entry, and return True when the run must stop."""
        del state.drift[drift_len:]  # no drift triple without a registry row
        print(f"[r2-archive] crash {_log_value(card_id)}: {type(exc).__name__}: {_log_value(exc)}")
        self.pending.append(card_id)
        run_wide = is_run_wide(exc)
        if not run_wide and len(self.pending) < CRASH_BREAKER:
            return False
        why = "run-wide error" if run_wide else f"circuit breaker: {CRASH_BREAKER} consecutive crashes"
        print(
            f"[r2-archive] STOPPED ({why}; last {type(exc).__name__}): no card charged. "
            "Fix the credentials, bucket, endpoint or shared bug and re-run."
        )
        self.pending.clear()
        state.partial_reason = f"run stopped early: {why}"  # no complete-run record for this run
        return True

    def charge(self, state: RunState) -> None:
        """Charge every pending crash as its own card's failure."""
        for cid in self.pending:
            state.tally(cid, "fail")
        self.pending.clear()
