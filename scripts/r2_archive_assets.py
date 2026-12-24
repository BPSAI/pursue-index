"""Content-addressed asset archive to Cloudflare R2.

Triggered by the auto-poll workflow on detected upstream CSV change, and on later
ticks for the tranche cards still without a registry row (``--worklist``, from
``r2_archive_backlog.py``). For every card in scope with an ``asset_url``, this script:

  1. HEADs the URL. Only a HEAD whose length AND ETag both equal the card's most
     recent registry row skips the GET, and the card is then counted
     ``head-unchanged (unverified)``: a HEAD never certifies bytes. A changed or
     missing length or ETag, or a HEAD error, fetches and hashes the card.
  2. GETs the bytes via the curl_cffi Chrome-TLS impersonation path the CSV fetcher
     uses (war.gov sits behind Akamai for PDFs too), STREAMED into the sha256 and a
     temporary file: no response body is ever held in memory.
  3. Computes ``sha256``. Equal to the card's LATEST registry row = unchanged.
     Anything else is a new row and drift, even when the sha equals an OLDER row
     (a revert to earlier bytes is a change).
  4. PUTs the file to ``archive/<sha256>.<ext>`` (append-only, content-addressed)
     and ``<card_id>.<ext>`` (current-version serving path; worker/pdf.js reads
     this exact key).
  5. Appends one row to ``data/asset-bytes-registry.jsonl`` with the full
     provenance tuple (card_id, asset_url, byte_sha256, byte_size, archive_key,
     current_key, fetched_at).

What this defeats (operator-stated 2026-05-11): "decent attempt to defeat scrapers
by keeping the same file name but serving other content." Archiving is by BYTES, not
URL: a same-URL replacement changes byte_sha256, lands at a new archive/<sha> key,
and the registry carries two rows for that card_id, queryable without re-fetching.

``--full-hash`` (the weekly verify) skips the HEAD shortcut: every published asset (PDF, IMG,
VID, AUD) is fetched and hashed. It requires ``--max-bytes-per-run``; exceeding the budget fails
the run non-zero naming how many cards were left unhashed, never a partial green run. A completed
run appends one record to ``full-hash-runs.jsonl`` (next to the registry, or ``--run-record``).

``--fail-on-drift`` (the daily and weekly gates) reads the registry itself, not
only what the run fetched: the poll lane appends new-sha rows without that flag,
so by the next run the fetched sha equals the latest row. Every row appended
since the previous complete verify run (the newest ``drift-gate-passes.jsonl``
marker a passing gate wrote, else the newest complete ``--full-hash`` record in
``full-hash-runs.jsonl``, else the last 8 days) whose sha differs from the same
card's previous row fails the run unless a ``resave-content-verified`` disposition
covers ``(card_id, new sha)``. A card's first row is net-new, never drift.

Fetch bounds: a redirect is followed only to a host of the manifest's own asset URLs or one in
``data/approved-asset-hosts.json`` (``--approved-hosts``), only over https on the default port;
each hop is logged by host. An asset past twice its last recorded size is still fetched and
hashed but raises a ``SIZE ALERT`` (``size_alerts=N``, never a failure); one past the absolute
ceiling fails that card.

Failure modes:

  * Missing R2 credentials → ``--full-hash`` (the weekly verify), a scoped run
    (``--worklist`` / ``--tranche``) and ``--require-credentials`` (both poll-lane runs
    pass it) fail closed, exit 1. An unscoped run without it warns, skips the archive
    step and exits 0. ``--dry-run`` needs none.
  * Per-card fetch failures → log the URL + error, continue to the next card; the
    registry only records successful archives.
  * Same byte sha already in archive → still upload ``<card_id>.<ext>``, skip the archive PUT.

``--worklist FILE`` (one card_id per line) or ``--tranche SHA12`` (the cards that
tranche's diff names; its manifest snapshot unless ``--manifest`` is given) scopes a
run to those cards, intersected with ``--asset-types``. An unknown card id or a
missing diff fails the run; neither combines with ``--full-hash``. A scoped
``--dry-run`` only lists the scoped cards and makes no request at all.

``--probation FILE`` (the backlog listing's due quarantined cards): such a card's failed fetch
is still charged by record mode but warned about, not counted as a run failure. It is read after
argument parsing (an unreadable file exits 2), needs ``--worklist``/``--tranche`` and is refused
with ``--full-hash`` (exit 2). ``--failed-out`` is written in a ``finally`` once card processing
begins, even on a crash; a card whose processing raises is charged as that card's failure (the run
continues and exits non-zero). A host off the approved list is never charged.

``--pace-seconds`` (default 1.0; 0 turns pacing off; the poll retry passes 1) spaces every HEAD, GET and redirect hop.
A run-wide failure (``_r2_crash.is_run_wide``: missing or partial credentials, an unreachable endpoint, or a
``ClientError`` coded AccessDenied, InvalidAccessKeyId, SignatureDoesNotMatch, NoSuchBucket or
ExpiredToken) stops the run with exit 1 and charges no card. So does the circuit breaker: 3
consecutive crashed cards, then one probe card; if the probe succeeds the 3 are charged as card-specific
failures and the run continues, if it crashes too (4 in a row) the run stops. Why: charging them
would quarantine the backlog over one outage. Fix: repair the credentials, bucket, endpoint or
shared bug, and re-run. Bypass: none; an isolated crash is charged to its own card, and drops
that card's pending drift entry.

``--asset-types PDF,IMG`` restricts a run to those types (the poll lane keeps large VID/AUD
fetches out of its 30-minute tick; the daily HEAD pass and weekly full hash cover all four).
A filtered ``--full-hash`` is never recorded as complete.

Bandwidth: first run ~5 GB; later runs re-GET only cards whose HEAD differs. Per-card pipeline: ``_r2_card.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse

# Make src/ importable when invoked as ``python scripts/r2_archive_assets.py``.
from pursue_index.paths import repo_root

_REPO_ROOT = repo_root()

from _r2_args import (
    ASSET_TYPES,
    DEFAULT_MANIFEST,
    DEFAULT_SNAPSHOTS,
    DEFAULT_TRANCHE_DIFFS,
    add_core_args,
    add_verify_args,
)
from _r2_card import _EXT_CONTENT_TYPES, _process_card  # noqa: F401  (map re-exported)
from _r2_crash import CrashStreak
from _r2_creds import make_r2_client, no_credentials
from _r2_drift_out import write_drift_out, write_failed_out
from _r2_drift_scan import (
    drift_window_start,
    gate_marker_path,
    gated_row_ids,
    registry_drift_since,  # noqa: F401  (re-exported)
    scan_registry,
)
from _r2_fetch import last_known_size, rows_for_asset
from _r2_hosts import ApprovedHostsError, load_approved_hosts, unlisted_card_hosts
from _r2_registry import append_registry, load_registry  # noqa: F401  (append_registry re-exported)
from _r2_run_state import (
    GATE_MARKER_SCHEMA,
    RunState,
    done_line,
    drift_outcome,
    full_hash_outcome,
    now_iso,
    staleness_outcome,
    write_run_record,
)
from _r2_scope import (
    ScopeError,
    add_scope_args,
    check_scope_args,
    is_scoped,
    load_cards,
    read_probation,
)
from _r2_verdict_bundle import VerdictBundleError, load_verdicts

from pursue_index.byte_dispositions import ByteDispositionError, load_byte_change_dispositions
from pursue_index.scrape.manifest import load_manifest


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    add_core_args(parser)
    add_verify_args(parser)
    add_scope_args(parser, DEFAULT_TRANCHE_DIFFS, DEFAULT_SNAPSHOTS)
    args = parser.parse_args(argv)
    check_scope_args(parser, args)
    if args.full_hash and not (args.max_bytes_per_run and args.max_bytes_per_run > 0):
        parser.error("--full-hash requires --max-bytes-per-run N (a positive byte count)")
    if args.max_bytes_per_run is not None and not args.full_hash:
        parser.error("--max-bytes-per-run only applies with --full-hash")
    if args.pace_seconds < 0:
        parser.error("--pace-seconds must be >= 0")
    if not args.asset_types or set(args.asset_types) - set(ASSET_TYPES):
        parser.error(f"--asset-types must be a non-empty subset of {','.join(ASSET_TYPES)}")
    return args


def _selection(cards, args) -> tuple[list, list, list]:
    """``(in_scope, eligible, selected)``: the cards of the chosen asset types, those of them
    with an upstream URL, and those cut to ``--limit``."""
    in_scope = [c for c in cards if c.asset_type in args.asset_types]
    eligible = [c for c in in_scope if c.asset_url]
    return in_scope, eligible, eligible[: args.limit] if args.limit else eligible


def _select_cards(cards, args, state: RunState) -> list:
    """The cards this run covers; records why a ``--full-hash`` run is not a complete one."""
    in_scope, eligible, selected = _selection(cards, args)
    state.no_upstream_url = len(in_scope) - len(eligible)
    if set(args.asset_types) != set(ASSET_TYPES):
        state.partial_reason = f"--asset-types {','.join(args.asset_types)} is a subset"
    if args.limit and args.limit < len(eligible):
        state.partial_reason = "--limit was set"
    return selected


def _run_cards(args, eligible, registry, client, state: RunState, approved=()) -> bool:
    """Process each card in order, stopping when the ``--full-hash`` byte budget is spent.

    Returns True when the run was stopped by a run-wide error or the crash breaker (3 ordinary
    crashes, then a probe card that crashes too); the cards that crashed in the stopping streak
    are then not charged. A successful probe charges the streak and the run continues; a streak
    ending the card list is charged by the end path.
    """
    streak = CrashStreak()  # crashed cards not yet charged: a breaker or run-wide stop drops them
    aborted = False
    try:
        for i, card in enumerate(eligible):
            if unlisted_card_hosts(card, approved, args.approved_hosts):
                streak.charge(state)  # an unlisted card ends the crash streak, as a success does
                state.tally(card.card_id, "unlisted")  # this row fails; nothing is fetched or recorded for it
                continue
            if args.full_hash:
                known = rows_for_asset(registry.get(card.card_id), card.asset_url, card.asset_filename)
                expected = last_known_size(known) or 0
                if state.bytes_hashed + expected > args.max_bytes_per_run:
                    state.over_budget, state.unhashed = True, len(eligible) - i
                    break
            drift_len = len(state.drift)
            try:
                result = _process_card(
                    card, registry, client, args.bucket, args.dry_run, args.registry, state
                )
            except Exception as exc:  # one card's crash is that card's failure, not the run's
                if streak.crashed(card.card_id, exc, state, drift_len):
                    aborted = True
                    break
                continue
            streak.succeeded(card.card_id, state)  # charges earlier crashes; logs a won probe
            state.tally(card.card_id, result)
            if args.full_hash and state.budget_hit:  # the budget left, not the asset, was the bound
                state.over_budget, state.unhashed = True, len(eligible) - i
                break
            if args.full_hash and state.bytes_hashed > args.max_bytes_per_run:
                state.over_budget, state.unhashed = True, len(eligible) - i - 1
                break
        streak.charge(state)
    finally:  # a crash still leaves the cards that failed before it
        write_failed_out(args, state)
    return aborted


def _drift_coverage(args: argparse.Namespace) -> tuple[dict, dict]:
    """The dispositions and /altered verdicts that may cover byte drift; both
    empty unless ``--fail-on-drift`` is set. Raises on an unreadable source."""
    if not args.fail_on_drift:
        return {}, {}
    return load_byte_change_dispositions(args.dispositions), load_verdicts(args.verdict_bundle)


def scoped_failure_outcome(args: argparse.Namespace, counts: dict) -> int:
    """1 when a scoped, non-dry run failed a fetch, else 0: otherwise a card that
    always fails (a 404, say) stays on the retry backlog while the job reports success."""
    return 1 if is_scoped(args) and not args.dry_run and counts["fail"] > 0 else 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if not read_probation(args):
        return 2
    try:
        dispositions, verdicts = _drift_coverage(args)
        approved = load_approved_hosts(args.approved_hosts)
        manifest, cards = load_cards(args, DEFAULT_MANIFEST, load_manifest)
    except (ByteDispositionError, VerdictBundleError, ApprovedHostsError, ScopeError) as exc:
        print(f"[r2-archive] ERROR: {exc}", file=sys.stderr)
        return 1
    if args.dry_run and is_scoped(args):  # list the scope; no request at all
        for c in _selection(cards, args)[2]:
            print(f"[r2-archive] DRY-RUN scoped {c.card_id} {c.asset_type} {c.asset_filename}")
        return 0
    registry = load_registry(args.registry)
    print(
        f"[r2-archive] registry has {sum(len(v) for v in registry.values())} "
        f"prior rows across {len(registry)} card_ids"
    )

    started, since, gated = now_iso(), drift_window_start(args), gated_row_ids(args)

    client = None if args.dry_run else make_r2_client()
    if client is None and not args.dry_run:
        # The skip must not hide an unlisted host: name each one and fail the run.
        # Only the cards this run would have processed count; others' hosts neither block nor allow.
        selected = _selection(cards, args)[2]
        unlisted = [c for c in selected if unlisted_card_hosts(c, approved, args.approved_hosts)]
        return max(no_credentials(args), 1 if unlisted else 0)

    state = RunState.for_run(args, manifest, approved, started)
    eligible = _select_cards(cards, args, state)
    state.begin(registry, manifest.cards, eligible)
    aborted = _run_cards(args, eligible, registry, client, state, approved)

    c = state.counts
    print(done_line(state))
    rc = full_hash_outcome(args, state) if args.full_hash else 0
    # The registry itself, not only this run's own findings: the poll lane appends
    # new-sha rows without --fail-on-drift, so the fetched sha can equal the latest row.
    seen, gated_ids = scan_registry(args, since, gated)
    drift_rc = drift_outcome(args, state, dispositions, seen, verdicts)
    write_drift_out(args.drift_out, state.drift)
    passed = not drift_rc and not aborted and not state.partial_reason  # an aborted run proves nothing
    if args.fail_on_drift and passed and not args.dry_run:
        write_run_record(
            gate_marker_path(args),
            {"schema": GATE_MARKER_SCHEMA, "completed_at": started, "gated_row_ids": gated_ids},
        )
    # A refused host fails the run in every mode, the poll lane included.
    unlisted, scoped = 1 if state.refused else 0, scoped_failure_outcome(args, c)
    return max(rc, drift_rc, staleness_outcome(args), unlisted, scoped, 1 if aborted else 0)


if __name__ == "__main__":
    sys.exit(main())
