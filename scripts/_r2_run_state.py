"""Run tallies and exit-code outcomes for ``r2_archive_assets.py``.

``RunState`` carries one run's counts and budget result; ``full_hash_outcome``,
``drift_outcome`` and ``staleness_outcome`` turn it into the exit code and the
complete-run record. Imported by ``r2_archive_assets.py`` after its bootstrap.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from _r2_ledger import probation_warning_line
from _r2_pace import Pacer
from _r2_verdict_bundle import covered_line, print_accepted_summary
from _wayback_annotations import escape_command

from pursue_index.byte_dispositions import RESAVE_CONTENT_VERIFIED

RUN_RECORD_NAME = "full-hash-runs.jsonl"
RUN_RECORD_SCHEMA = "pursue-full-hash-run/v1"
# Written by a --fail-on-drift run (daily or weekly) whose drift gate passed; its
# ``completed_at`` is the START of that run, so the next gate rescans from there.
GATE_MARKER_NAME = "drift-gate-passes.jsonl"
GATE_MARKER_SCHEMA = "pursue-drift-gate-pass/v1"
BOOTSTRAP_WINDOW_DAYS = 8


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def bootstrap_start(now: datetime) -> str:
    """The scan start used when a run's own start is unknown: the whole bootstrap window."""
    return (now - timedelta(days=BOOTSTRAP_WINDOW_DAYS)).isoformat()


@dataclass
class RunState:
    """Per-run tallies shared by ``_process_card`` and ``main``."""

    full_hash: bool = False
    bytes_hashed: int = 0
    # (card_id, old_sha, new_sha) for each card that already had registry rows
    # and now has a row whose bytes differ from the LATEST row (a revert to an
    # earlier row's bytes counts: the latest is what was published last).
    drift: list[tuple[str, str, str]] = field(default_factory=list)
    counts: dict[str, int] = field(
        default_factory=lambda: {
            "new": 0, "unchanged": 0, "head-unchanged": 0, "archive-hit": 0, "fail": 0,
        }
    )
    failed: list[str] = field(default_factory=list)  # card_ids ``_process_card`` returned "fail" for
    unlisted_host: int = 0  # cards refused because their asset host is not approved
    refused: int = 0  # unapproved-host refusals: the manifest host and a redirect host
    probation: frozenset[str] = frozenset()  # quarantined cards retried by this run (``--probation``)
    probation_failed: int = 0  # probation cards that failed again: charged, warned, not a run failure
    over_budget: bool = False
    unhashed: int = 0
    partial_reason: str = ""  # why a run covered fewer cards than the manifest has
    cards_hashed: int = 0
    no_upstream_url: int = 0
    # Hosts of the manifest's asset URLs plus the approved list; every fetch and redirect
    # must stay inside it.
    allowed_hosts: frozenset[str] = frozenset()
    encoded_fetches: int = 0  # content-encoded assets fetched and hashed in full (no HEAD shortcut)
    encoded_bytes: int = 0
    size_alerts: int = 0  # assets past the x2 growth cap (alerts, not failures)
    started_at: str = ""  # when the run began; recorded so a rescan can start before its rows
    byte_budget: int | None = None  # ``--max-bytes-per-run``; caps each fetch's ceiling
    budget_hit: bool = False  # a fetch stopped at the budget left, not at its own ceiling
    pacer: Pacer = field(default_factory=lambda: Pacer(0))  # gap between HEAD/GET requests

    @classmethod
    def for_run(cls, args, manifest, approved: frozenset[str], started: str) -> RunState:
        """A run's state: its budget and the approved hosts (the manifest may not widen them)."""
        # The byte budget belongs to the weekly full-hash pass only; a poll or daily run
        # never carries one, so its fetches keep their own ceilings.
        budget = args.max_bytes_per_run if args.full_hash else None
        state = cls(full_hash=args.full_hash, started_at=started, byte_budget=budget)
        state.allowed_hosts = approved
        state.probation = getattr(args, "probation", None) or frozenset()
        state.pacer = Pacer(getattr(args, "pace_seconds", 0))
        return state

    def tally(self, card_id: str, result: str) -> None:
        """Count one ``_process_card`` result; a fetch failure also names its card."""
        # "refused" (an unapproved host) counts as a failure but is never listed for the ledger.
        if result in ("refused", "unlisted"):  # unlisted: a manifest host that is not approved
            self.refused += 1
            self.unlisted_host += result == "unlisted"
            result = "refused"
        if result == "fail" and card_id in self.probation:
            # Still listed (charged again, last_charged refreshed) but not a failure of this run.
            self.failed.append(card_id)
            self.probation_failed += 1
            print(probation_warning_line(card_id))
            return
        key = "fail" if result == "refused" else result
        self.counts[key] = self.counts.get(key, 0) + 1
        if result == "fail":
            self.failed.append(card_id)

    def fetch_ceiling(self, ceiling: int) -> int:
        """``ceiling``, cut to what is left of a full-hash run's byte budget."""
        if not self.full_hash or self.byte_budget is None:
            return ceiling
        return min(ceiling, max(self.byte_budget - self.bytes_hashed, 0))

    def note_hashed(self, size: int, encoded: bool = False) -> None:
        """Count ``size`` hashed bytes; an encoded asset also counts as an encoded-head fetch."""
        self.bytes_hashed += size
        if encoded:
            self.encoded_fetches, self.encoded_bytes = self.encoded_fetches + 1, self.encoded_bytes + size

    def begin(self, registry, cards, eligible) -> None:
        """Record the eligible count, announce it, and warn about asset-type changes."""
        from _r2_type_change import warn_type_changes

        self.cards_hashed = len(eligible)
        print(f"[r2-archive] processing {len(eligible)} eligible cards")
        warn_type_changes(registry, cards, eligible)

    def summary_line(self) -> str:
        return f"[r2-archive] encoded-head fetches: {self.encoded_fetches} (bytes {self.encoded_bytes})"

    def note_growth(self, card_id: str, known: int | None, size: int, cap: int) -> None:
        """Alert, without failing the card, when an asset with a known size passed its cap."""
        if isinstance(known, int) and known > 0 and size > cap:
            self.size_alerts += 1
            print(f"[r2-archive] SIZE ALERT: {_log_value(card_id)} {known} -> {size} (over the 2x growth cap)")


def write_run_record(path: Path, entry: dict[str, Any]) -> None:
    """Append one complete-run record (one JSON object per line)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")


def full_hash_outcome(args, state: RunState) -> int:
    """Exit code for a ``--full-hash`` run; writes the complete-run record on success."""
    if state.over_budget:
        print(
            f"[r2-archive] FULL-HASH FAILED: byte budget {args.max_bytes_per_run} exceeded "
            f"after {state.bytes_hashed} bytes; {state.unhashed} card(s) left unhashed. "
            "No complete-run record written.",
            file=sys.stderr,
        )
        return 1
    fails = state.counts["fail"]
    if fails or state.partial_reason:
        why = f"{fails} card(s) failed to fetch" if fails else state.partial_reason
        print(
            f"[r2-archive] FULL-HASH INCOMPLETE: {why}. No complete-run record written.",
            file=sys.stderr,
        )
        return 1
    if not args.dry_run:
        done = datetime.now(UTC)
        write_run_record(
            args.run_record or args.registry.parent / RUN_RECORD_NAME,
            {
                "schema": RUN_RECORD_SCHEMA,
                "started_at": state.started_at or bootstrap_start(done),
                "completed_at": done.isoformat(),
                "cards_hashed": state.cards_hashed,
                "bytes_hashed": state.bytes_hashed,
                "drift_count": len(state.drift),
                "no_upstream_url": state.no_upstream_url,
            },
        )
    return 0


def newest_complete_run(path: Path, now: datetime | None = None) -> datetime | None:
    """Newest ``completed_at`` in the run records; junk lines and future dates are ignored."""
    now = now or datetime.now(UTC)
    newest: datetime | None = None
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        try:
            when = datetime.fromisoformat(json.loads(line)["completed_at"])
        except (ValueError, KeyError, TypeError):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        if when > now + timedelta(minutes=5):
            continue  # a record dated in the future is not evidence of a past run
        if newest is None or when > newest:
            newest = when
    return newest


def staleness_outcome(args) -> int:
    """1 when the weekly full-hash record is missing or older than the allowed age."""
    if args.max_full_hash_age_days is None or args.full_hash:
        return 0
    path = args.run_record or args.registry.parent / RUN_RECORD_NAME
    newest = newest_complete_run(path)
    if newest is None:
        print(
            f"[r2-archive] STALE: no complete full-hash run on record in {path}",
            file=sys.stderr,
        )
        return 1
    age = datetime.now(UTC) - newest
    if age > timedelta(days=args.max_full_hash_age_days):
        print(
            f"[r2-archive] STALE: the newest complete full-hash run finished "
            f"{newest.isoformat()}, {age.days} days ago "
            f"(more than {args.max_full_hash_age_days} days)",
            file=sys.stderr,
        )
        return 1
    return 0


def _log_value(value: object) -> str:
    """``value`` for a log line: ``%``, CR and LF escaped, and a leading ``::`` defused."""
    text = escape_command(value)
    return "\\" + text if text.startswith("::") else text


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
        return True

    def charge(self, state: RunState) -> None:
        """Charge every pending crash as its own card's failure."""
        for cid in self.pending:
            state.tally(cid, "fail")
        self.pending.clear()


def done_line(state: RunState) -> str:
    """The closing ``done:`` summary line of a run."""
    c = state.counts
    return (
        f"[r2-archive] done: new={c['new']} unchanged={c['unchanged']} "
        f"head-unchanged (unverified)={c['head-unchanged']} archive-hit={c['archive-hit']} fail={c['fail']} "
        f"unlisted_host={state.unlisted_host} refused={state.refused} probation_failed={state.probation_failed} "
        f"size_alerts={state.size_alerts} no-upstream-url={state.no_upstream_url}"
    )


def drift_outcome(args, state: RunState, dispositions, registry_drift=(), verdicts=None) -> int:
    """1 when ``--fail-on-drift`` and a drifted card has no covering disposition.

    ``registry_drift`` is the registry scan (rows any lane appended since the previous
    complete run); it is merged with what this run detected itself. ``verdicts`` maps
    ``(card_id, old, new)`` to an operator verdict (see ``_r2_verdict_bundle``); a pair
    is covered only by a verdict naming that exact pair."""
    if not args.fail_on_drift:
        return 0
    uncovered, accepted = [], []
    for card_id, old, new in dict.fromkeys([*state.drift, *registry_drift]):
        disp = dispositions.get((card_id, new))
        if disp is not None and disp.disposition == RESAVE_CONTENT_VERIFIED:
            print(f"[r2-archive] drift covered by a disposition: {_log_value(card_id)} {_log_value(old)} -> {_log_value(new)}")
        elif (verdict := (verdicts or {}).get((card_id, old, new))) is not None:
            print(covered_line(card_id, old, new, verdict))
            accepted.append((card_id, verdict))
        else:
            uncovered.append((card_id, old, new))
    print_accepted_summary(accepted)
    for card_id, old, new in uncovered:
        print(
            f"[r2-archive] BYTE DRIFT: {_log_value(card_id)} old sha {_log_value(old)} "
            f"-> new sha {_log_value(new)} "
            "(no resave-content-verified disposition or /altered verdict covers it)",
            file=sys.stderr,
        )
    return 1 if uncovered else 0
