"""Run-wide error classification and the consecutive-crash circuit breaker.

``is_run_wide`` tells a failure of the whole run (credentials, bucket, endpoint) from one
card's crash; ``CrashStreak`` holds crashed cards uncharged until a later success or the end
of the run charges them, and drops them when the run stops. After ``CRASH_BREAKER`` ordinary crashes
one probe card decides: success charges the streak and the run continues, a 4th crash stops it. Split out of ``_r2_run_state``
for size; imported by ``r2_archive_assets.py`` after its bootstrap.
"""

from __future__ import annotations

from _r2_run_state import RunState, _log_value

# Run-wide error classification and the consecutive-crash circuit breaker (see r2_archive_assets).
RUN_WIDE_CODES = frozenset(
    {"AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch", "NoSuchBucket", "ExpiredToken"}
)
RUN_WIDE_CLASSES = frozenset(
    {"NoCredentialsError", "PartialCredentialsError", "EndpointConnectionError", "PointerUnrecordedError"}
)
CRASH_BREAKER = 3  # consecutive ordinary crashes after which one probe card decides


class PointerUnrecordedError(Exception):
    """A crash after a card's current-pointer PUT and before its registry row was appended.

    The archive and the registry now disagree for ``card_id``; it is run-wide so the run stops
    uncharged and the next run re-fetches the card and records it. The pointer is not rolled back.
    """

    def __init__(self, card_id: str, cause: BaseException) -> None:
        super().__init__(
            f"the current pointer for card {card_id} may be unrecorded after "
            f"{type(cause).__name__}: {cause}; re-run to re-fetch and record it"
        )
        self.card_id = card_id


def is_run_wide(exc: BaseException) -> bool:
    """True when ``exc`` is a failure of the whole run, not of one card.

    Matched by class name and error code so this imports without botocore. A
    ``PointerUnrecordedError`` (a crash after the pointer PUT) counts as run-wide.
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
    """Crashed cards not yet charged; a stop drops them, a later success or the end charges them.

    At ``CRASH_BREAKER`` consecutive ordinary crashes the streak does not stop the run: the next
    card is a probe. A probe that succeeds shows the crashes were card-specific, so ``succeeded``
    charges them and the run goes on; a probe that crashes too is the 4th in a row and stops the run
    uncharged. A run-wide error stops at once at any length. A streak that ends the card list has no
    probe card; the end path's ``charge`` charges it. A card skipped as unlisted ends the streak:
    the run loop calls ``charge``, which charges the pending crashes and resets the count.
    """

    def __init__(self) -> None:
        self.pending: list[str] = []
        self.probing = False  # the streak is at CRASH_BREAKER; the next card is the probe

    def crashed(self, card_id: str, exc: Exception, state: RunState, drift_len: int) -> bool:
        """Log the crash, drop the card's drift entry, and return True when the run must stop."""
        del state.drift[drift_len:]  # no drift triple without a registry row
        print(f"[r2-archive] crash {_log_value(card_id)}: {type(exc).__name__}: {_log_value(exc)}")
        self.pending.append(card_id)
        run_wide = is_run_wide(exc)
        if not run_wide and not self.probing:
            self.probing = len(self.pending) >= CRASH_BREAKER
            return False
        if run_wide:
            why = "run-wide error"
        else:
            why = (
                f"circuit breaker: {CRASH_BREAKER} consecutive crashes, then probe card "
                f"{_log_value(card_id)} crashed too"
            )
        print(
            f"[r2-archive] STOPPED ({why}; last {type(exc).__name__}): no card charged. "
            "Fix the credentials, bucket, endpoint or shared bug and re-run."
        )
        self.pending.clear()
        self.probing = False
        state.partial_reason = f"run stopped early: {why}"  # no complete-run record for this run
        return True

    def succeeded(self, card_id: str, state: RunState) -> None:
        """A card finished without crashing: charge the pending crashes (logging a won probe)."""
        if self.probing:
            print(
                f"[r2-archive] probe {_log_value(card_id)} succeeded: charging "
                f"{len(self.pending)} crashed cards as card-specific failures"
            )
        self.charge(state)

    def charge(self, state: RunState) -> None:
        """Charge every pending crash as its own card's failure."""
        for cid in self.pending:
            state.tally(cid, "fail")
        self.pending.clear()
        self.probing = False
