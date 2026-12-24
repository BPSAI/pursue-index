"""Content-addressed asset archive to Cloudflare R2.

Triggered by the auto-poll workflow on detected upstream CSV change, and on later
ticks for the tranche cards still without a registry row (``--worklist``, from
``r2_archive_backlog.py``). For every card in scope with an ``asset_url``, this script:

  1. HEADs the URL to get current content-length / ETag.
  2. Compares against the most recent registry row for that
     ``card_id``. Only a HEAD whose length AND ETag both equal that row's
     skips the GET, and the card is then counted ``head-unchanged
     (unverified)``: a HEAD never certifies bytes. A changed or missing
     length or ETag, or a HEAD error, fetches and hashes the card.
  3. Otherwise GETs the bytes via the same curl_cffi Chrome-TLS
     impersonation path the CSV fetcher uses (war.gov sits behind
     Akamai for PDFs too). Every type is STREAMED: chunks feed the sha256
     and a temporary file, so no response body is ever held in memory.
  4. Computes ``sha256`` over the bytes. Equal to the card's LATEST registry
     row = unchanged. Anything else is a new row and drift, even when the
     sha equals an OLDER row (a revert to earlier bytes is a change).
  5. PUTs the file to BOTH:

       ``archive/<sha256>.<ext>``       — append-only, content-addressed
       ``<card_id>.<ext>``              — current-version serving path
                                          (worker/pdf.js continues to
                                          read this exact key)

  6. Appends one row to ``data/asset-bytes-registry.jsonl`` with the
     full provenance tuple (card_id, asset_url, byte_sha256,
     byte_size, archive_key, current_key, fetched_at).

What this defeats (operator-stated 2026-05-11): "decent attempt to
defeat scrapers by keeping the same file name but serving other
content." A silent same-URL-different-bytes overlay can't fool the
archive because we content-address by BYTES, not by URL. If
upstream replaces the file at the same URL with content of equal
length and similar shape, byte_sha256 changes, the new version
lands at a new archive/<sha> key, and the registry now carries two
rows for that card_id — the diff is queryable from the JSONL
without re-fetching anything.

``--full-hash`` mode (the weekly verify) skips the HEAD shortcut: every
published asset (PDF, IMG, VID, AUD) is fetched and hashed. It requires
``--max-bytes-per-run``; exceeding the budget fails the run non-zero and
names how many cards were left unhashed, never a partial run with a green
exit. A completed run appends one record to ``full-hash-runs.jsonl`` (next
to the registry, or ``--run-record``); an incomplete run writes none.

``--fail-on-drift`` (the daily and weekly gates) reads the registry itself, not
only what the run fetched: the poll lane appends new-sha rows without that flag,
so by the next run the fetched sha equals the latest row. Every row appended
since the previous complete verify run (the newest ``drift-gate-passes.jsonl``
marker a passing gate wrote, else the newest complete ``--full-hash`` record in
``full-hash-runs.jsonl``, else the last 8 days) whose sha differs from the same
card's previous row fails the run unless a ``resave-content-verified`` disposition
covers ``(card_id, new sha)``. A card's first row is net-new, never drift.

Fetch bounds: a redirect is followed only to a host of the manifest's own asset URLs or
one listed in ``data/approved-asset-hosts.json`` (``--approved-hosts``), and only over
https on the default port; each hop is logged by host. An asset past twice its last
recorded size is fetched and hashed as usual and raises a ``SIZE ALERT`` (counted as
``size_alerts=N``, never a failure); one past the absolute ceiling fails that card.

Failure modes:

  * Missing R2 credentials → ``--full-hash`` (the weekly verify), a scoped run
    (``--worklist`` / ``--tranche``) and ``--require-credentials`` (both poll-lane
    runs pass it) fail closed, exit 1. An unscoped run without that flag warns,
    skips the archive step and exits 0. ``--dry-run`` needs none.
  * Per-card fetch failures → log the URL + error, continue to the
    next card. The registry only records successful archives.
  * Same byte sha already in archive → idempotent: still upload to
    ``<card_id>.<ext>`` (current pointer) but skip the archive PUT.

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

``--pace-seconds`` (default 1.0; 0 turns pacing off; the poll retry passes 1 explicitly) spaces
every HEAD, GET and redirect hop to the asset host.

A run-wide failure (``_r2_crash.is_run_wide``: missing or partial credentials, an unreachable endpoint, or a
``ClientError`` coded AccessDenied, InvalidAccessKeyId, SignatureDoesNotMatch, NoSuchBucket or
ExpiredToken) stops the run with exit 1 and charges no card. So does the circuit breaker: 3
consecutive crashed cards, then one probe card; if the probe succeeds the 3 are charged as card-specific
failures and the run continues, if it crashes too (4 in a row) the run stops. Why: charging them would quarantine the backlog over one outage. Fix:
repair the credentials, bucket or endpoint, or the shared bug, and re-run. Bypass: none; a single
isolated crash is still charged to its own card. A crash also drops that card's pending drift entry.

``--asset-types PDF,IMG`` restricts a run to those types (the poll lane uses it
to keep large VID/AUD fetches out of the 30-minute tick; the daily HEAD pass and
the weekly full hash cover all four). A filtered ``--full-hash`` is never recorded
as complete.

Bandwidth note: first run is ~5 GB total across the referenced assets.
Subsequent runs HEAD first and re-GET only cards whose HEAD differs from
the last registry entry; ``--full-hash`` re-GETs everything.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
import tempfile

# Make src/ importable when invoked as ``python scripts/r2_archive_assets.py``.
from pursue_index.paths import repo_root

_REPO_ROOT = repo_root()

from _r2_archive_put import put_archive_and_current
from _r2_crash import CrashStreak, PointerUnrecordedError
from _r2_creds import make_r2_client, no_credentials
from _r2_drift_out import add_drift_out_arg, add_failed_out_arg, write_drift_out, write_failed_out
from _r2_drift_scan import (
    drift_window_start,
    gate_marker_path,
    gated_row_ids,
    registry_drift_since,  # noqa: F401  (re-exported)
    scan_registry,
)
from _r2_fetch import (
    FetchOverCapError,
    FetchRefusedError,
    byte_cap,
    fetch_asset,
    for_card,
    hard_ceiling,
    head_asset,
    head_identical,
    last_known_size,
    rows_for_asset,
)
from _r2_hosts import ApprovedHostsError, load_approved_hosts, unlisted_card_hosts
from _r2_registry import append_registry, load_registry
from _r2_run_state import (
    GATE_MARKER_SCHEMA,
    RUN_RECORD_NAME,
    RunState,
    _log_value,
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
from _r2_verdict_bundle import VerdictBundleError, add_verdict_bundle_arg, load_verdicts

from pursue_index.byte_dispositions import (
    ByteDispositionError,
    load_byte_change_dispositions,
)
from pursue_index.card_id import require_card_id
from pursue_index.scrape.manifest import load_manifest

DEFAULT_MANIFEST = _REPO_ROOT / "data" / "manifests" / "latest.json"
DEFAULT_REGISTRY = _REPO_ROOT / "data" / "asset-bytes-registry.jsonl"
DEFAULT_DISPOSITIONS = _REPO_ROOT / "data" / "byte-change-dispositions.jsonl"
DEFAULT_VERDICT_BUNDLE = _REPO_ROOT / "web" / "src" / "data" / "verdict-bundle.json"
DEFAULT_APPROVED_HOSTS = _REPO_ROOT / "data" / "approved-asset-hosts.json"
DEFAULT_TRANCHE_DIFFS = _REPO_ROOT / "data" / "tranche-diffs"
DEFAULT_SNAPSHOTS = _REPO_ROOT / "data" / "manifests" / "snapshots"
DEFAULT_BUCKET = "pursue-pdfs"
# Every asset type the registry tracks.
ASSET_TYPES = ("PDF", "IMG", "VID", "AUD")


# Allowlisted asset extensions and the Content-Type stored for each.
# asset_filename comes from the upstream CSV, so both the key suffix and
# the stored Content-Type are taken from this map, never derived from
# the raw filename. A filename whose extension is not listed here is
# refused rather than archived under a guessed key or type.
_EXT_CONTENT_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "mp4": "video/mp4",
    "m4v": "video/x-m4v",
    "mov": "video/quicktime",
    "webm": "video/webm",
    "mp3": "audio/mpeg",
    "m4a": "audio/mp4",
    "wav": "audio/wav",
}


def _build_keys(card, byte_sha: str) -> tuple[str, str, str]:
    """Return (archive_key, current_key, content_type) for a card's bytes.

    Raises ``ValueError`` when the card_id is not a well-formed corpus id
    or the filename's extension is not in ``_EXT_CONTENT_TYPES``.
    """
    card_id = require_card_id(card.card_id)
    ext = Path(card.asset_filename or "").suffix.lstrip(".").lower()
    content_type = _EXT_CONTENT_TYPES.get(ext)
    if content_type is None:
        raise ValueError(
            f"unsupported asset extension {ext[:16]!r} for card {card_id}"
        )
    archive_key = f"archive/{byte_sha}.{ext}"
    current_key = f"{card_id}.{ext}"
    return archive_key, current_key, content_type


def _process_card(
    card,
    registry: dict[str, list[dict]],
    client,
    bucket: str,
    dry_run: bool,
    registry_path: Path,
    state: RunState | None = None,
) -> str:
    """Return 'new' | 'unchanged' | 'archive-hit' | 'head-unchanged' | 'fail' | 'refused'.

    ``unchanged`` means the bytes were fetched, hashed and equal the latest registry row
    of the same asset URL. ``head-unchanged`` means HEAD matched and nothing was hashed
    (unverified). Bytes equal to an older row are a change, not unchanged.
    """
    state = state or RunState()
    # Validate id and extension before any network or storage call; the
    # sha placeholder is replaced once the real bytes are hashed.
    try:
        _build_keys(card, "0" * 64)
    except ValueError as exc:
        print(f"[r2-archive] refused {_log_value(str(card.card_id)[:40])}: {_log_value(exc)}")
        return "fail"

    # Only this asset's rows: a card's newest row may belong to another asset.
    rows = rows_for_asset(registry.get(card.card_id), card.asset_url, card.asset_filename)
    hosts = state.allowed_hosts
    with for_card(card.card_id):
        head = head_asset(card.asset_url, hosts, before_request=state.pacer.wait)
    cl, etag, last_modified = head
    # A HEAD answer is never proof of unchanged bytes. Only a HEAD that agrees
    # with the last row (size + ETag, or size + Last-Modified when there is no
    # ETag) is trusted to skip the fetch, and
    # then the card is reported as unverified, not unchanged.
    if not state.full_hash and head_identical(
        rows, cl, etag, last_modified, encoded=getattr(head, "encoded", False)
    ):
        return "head-unchanged"

    with tempfile.TemporaryDirectory(prefix="r2-archive-") as tmp:
        body = Path(tmp) / "asset"
        ceiling = state.fetch_ceiling(hard_ceiling(rows))
        try:
            with for_card(card.card_id):
                byte_sha, size = fetch_asset(
                    card.asset_url, body, max_bytes=ceiling, allowed_hosts=hosts,
                    known_size=last_known_size(rows), before_request=state.pacer.wait,
                )
        except FetchOverCapError as exc:
            state.budget_hit = ceiling < hard_ceiling(rows)
            print(f"[r2-archive] over the hard ceiling {_log_value(card.card_id)}: {_log_value(exc)}")
            return "fail"
        except Exception as exc:
            kind = "refused" if (r := isinstance(exc, FetchRefusedError)) else "fetch fail"
            print(f"[r2-archive] {kind} {_log_value(card.card_id)}: {_log_value(exc)}")
            return "refused" if r else "fail"
        state.note_growth(card.card_id, last_known_size(rows), size, byte_cap(rows))
        state.note_hashed(size, encoded=getattr(head, "encoded", False))
        # Only the LATEST row decides: bytes equal to an older row are a revert.
        # Same-hash rows are expected in the registry: it is an append-only record
        # of what each run observed, and earlier runs (before each asset was compared
        # with its own rows) appended rows whose sha repeats that asset's previous
        # one. They record no change, so readers collapse rows by sha before
        # calling anything changed (web/scripts/build_byte_history.mjs does).
        if rows and rows[-1].get("byte_sha256") == byte_sha:
            return "unchanged"
        fetched = (body, byte_sha, size, (etag, last_modified))
        sink = (client, bucket, dry_run, registry_path)
        return _archive_new_bytes(card, rows, fetched, sink, state)


def _archive_new_bytes(
    card,
    rows: list[dict],
    fetched: tuple[Path, str, int, tuple[str | None, str | None]],
    sink: tuple,
    state: RunState,
) -> str:
    """PUT the fetched file, append the registry row, and note drift against the latest row.

    A crash before the PUT is that card's failure. A crash after it leaves a current pointer the
    registry does not record, so it is raised as ``PointerUnrecordedError``: run-wide, the run
    stops uncharged naming the card, and the next run re-fetches and records it (no rollback).
    """
    body, byte_sha, size, (etag, last_modified) = fetched
    client, bucket, dry_run, registry_path = sink
    archive_key, current_key, content_type = _build_keys(card, byte_sha)
    archive_hit = False
    if not dry_run:
        archive_hit = put_archive_and_current(
            client, bucket, archive_key, current_key, body, content_type
        )
    try:
        entry = {
            "card_id": card.card_id, "asset_url": str(card.asset_url),
            "asset_filename": card.asset_filename, "byte_sha256": byte_sha, "byte_size": size,
            "upstream_etag": etag, "upstream_last_modified": last_modified,
            "archive_key": archive_key, "current_key": current_key, "fetched_at": now_iso(),
        }
        if rows:
            state.drift.append((card.card_id, rows[-1].get("byte_sha256", ""), byte_sha))
        return _record_or_dryrun(entry, dry_run, archive_hit, registry_path)
    except Exception as exc:
        if dry_run:
            raise
        raise PointerUnrecordedError(str(card.card_id), exc) from exc


def _record_or_dryrun(
    entry: dict,
    dry_run: bool,
    archive_hit: bool,
    registry_path: Path,
) -> str:
    if dry_run:
        print(
            f"[r2-archive] DRY-RUN would archive "
            f"{entry['card_id']} -> {entry['byte_sha256'][:12]} "
            f"({entry['byte_size']} B)"
        )
        return "new"
    # Use the CLI-supplied registry path, not the module default —
    # tests/dev runs that pass `--registry /tmp/test.jsonl` previously
    # *read* from the test file but *wrote* to the production registry,
    # a high-blast-radius footgun.
    append_registry(registry_path, entry)
    label = "archive-hit" if archive_hit else "new"
    print(
        f"[r2-archive] {label}: {entry['card_id']} -> "
        f"{entry['byte_sha256'][:12]} ({entry['byte_size']} B)"
    )
    return label


def _core_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--manifest", type=Path, default=None,
        help="Manifest to read (default: latest.json; with --tranche, that tranche's snapshot).",
    )
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument(
        "--approved-hosts",
        type=Path,
        default=DEFAULT_APPROVED_HOSTS,
        help="JSON list of hosts a redirect may reach besides the manifest's own "
        "(add a CDN host there when the upstream starts redirecting to one).",
    )
    parser.add_argument("--bucket", type=str, default=DEFAULT_BUCKET)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip R2 puts and registry writes; just print what would happen.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Process at most this many cards (testing). 0 = no limit.",
    )
    parser.add_argument(
        "--asset-types",
        type=lambda v: tuple(t.strip().upper() for t in v.split(",") if t.strip()),
        default=ASSET_TYPES,
        help=f"Comma-separated asset types to process (default: {','.join(ASSET_TYPES)}). "
        "The poll lane passes PDF,IMG.",
    )
    parser.add_argument(
        "--pace-seconds", type=float, default=1.0,
        help="Gap between requests to the asset host, HEAD pass included (default 1.0; 0 turns pacing off).",
    )


def _verify_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--full-hash",
        action="store_true",
        help="Fetch and hash every published asset, whatever HEAD reports. "
        "Requires --max-bytes-per-run. Fails when R2 credentials are missing, as do "
        "scoped runs and --require-credentials; an unscoped run warns and skips.",
    )
    parser.add_argument(
        "--max-bytes-per-run",
        type=int,
        default=None,
        help="Byte budget for --full-hash. Exceeding it fails the run, naming "
        "the cards left unhashed.",
    )
    parser.add_argument(
        "--run-record",
        type=Path,
        default=None,
        help=f"Where a complete --full-hash run is recorded "
        f"(default: {RUN_RECORD_NAME} beside the registry).",
    )
    parser.add_argument(
        "--fail-on-drift",
        action="store_true",
        help="Exit non-zero, after the rows are written, when a card that already "
        "had registry rows now has a different sha (detected by this run, or by any "
        "lane's row appended since the previous complete run), unless a matching "
        "resave-content-verified disposition covers it.",
    )
    parser.add_argument("--dispositions", type=Path, default=DEFAULT_DISPOSITIONS)
    add_verdict_bundle_arg(parser, DEFAULT_VERDICT_BUNDLE)
    add_drift_out_arg(parser)
    add_failed_out_arg(parser)
    parser.add_argument(
        "--gate-marker",
        type=Path,
        default=None,
        help="Where a passing --fail-on-drift run is marked (default: drift-gate-passes.jsonl "
        "beside the registry). The drift gate also scans every registry row appended since "
        "the newest marker, else since the newest complete --full-hash record, else the "
        "last 8 days.",
    )
    parser.add_argument(
        "--max-full-hash-age-days",
        type=int,
        default=None,
        help="Exit non-zero, after the run, when the newest complete --full-hash "
        "record is older than this many days or there is none.",
    )


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    _core_args(parser)
    _verify_args(parser)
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
