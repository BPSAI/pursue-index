"""Content-addressed asset archive to Cloudflare R2; ``--help`` text lives in ``_r2_help.py``."""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse

import _r2_card
from _r2_args import (
    ASSET_TYPES,
    DEFAULT_MANIFEST,
    DEFAULT_SNAPSHOTS,
    DEFAULT_TRANCHE_DIFFS,
    add_core_args,
    add_verify_args,
)
from _r2_card import _EXT_CONTENT_TYPES  # noqa: F401  (re-exported for r2_pin_removed)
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
from _r2_help import HELP_DESCRIPTION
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
    parser = argparse.ArgumentParser(description=HELP_DESCRIPTION)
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
                result = _r2_card._process_card(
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
