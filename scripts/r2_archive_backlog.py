"""List tranche cards whose PDF/IMG bytes have no asset-bytes-registry row yet.

The poll lane's R2 archive used to run once per CSV sha; a tick without credentials
left a tranche with no registry rows and nothing retried it (d003b03368b9). This is
the retry's detector: every card a tranche-diff names (new content, restored and
confirmed-rename rows) that is still in the current listing, of the chosen asset
types, with an upstream URL and no registry row for that asset, goes on the worklist.

The current listing is the manifest snapshot of ``data/last-known-csv-sha.txt``'s
sha, else (a benign sha takes no snapshot) the newest snapshot in ``index.json``.
A card upstream no longer lists is not retried.

A row in any ``--registry`` (repeatable: main's, and the rolling branch's rows still
awaiting merge) counts as present. Writes the worklist (one card_id per line) to ``--worklist-out`` and prints
``count=N``, ``manifest=PATH`` and ``worklist=PATH`` lines (for ``$GITHUB_OUTPUT``);
the per-tranche tally goes to stderr. Reads local files only; no network.

Failure ledger: ``--ledger`` (``data/r2-archive-retry-failures.json``, card_id -> count of
consecutive failed retries; see ``_r2_ledger``) caps the retry. A missing card whose count
for its current asset URL is at or above ``--quarantine-after`` (default 3) goes on no worklist; it is counted as
``quarantined=N`` and gets one ``::warning::`` line on stderr (card_id and count only, escaped), so
``count=`` covers non-quarantined cards and a card that can never succeed stops failing
every poll run. A quarantined card whose ``last_charged`` is 24 h or more before ``--now``
(default: the real UTC time) is due: it goes back on the worklist, its card_id is written to
``--probation-out`` and counted as ``probation=N`` (``count=`` includes it; ``quarantined=``
counts only the cards still held off the worklist). The archive run's ``--probation`` makes a
due card's failure re-charge it (refreshing ``last_charged``) without failing the run; a due
card that succeeds gets a row and record mode removes its entry. ``--record`` is the other mode: given ``--worklist`` (the retried cards) and
``--failed-in`` (the archive run's ``--failed-out`` file), it adds 1 (and stamps ``last_charged`` ``--now``) to each worklist card
that is in the failed list and still without a row, removes every entry whose card now
has a row, and prints ``failed=N`` / ``recovered=N`` / ``dropped=N`` (a worklist card
gone from the manifest). An absent ``--failed-in`` file means the archive run processed
no cards: the ledger is left alone. A malformed ledger or failed-in file is ``ERROR`` on
stderr and exit 2.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
import json
from typing import Any

from _r2_head import rows_for_asset
from _r2_ledger import (
    LedgerError,
    effective_count,
    load_failed,
    load_ledger,
    now_arg,
    record_pass,
    save_ledger,
    split_held,
    warning_line,
)
from _r2_registry import load_registry
from _r2_scope import ScopeError, tranche_card_ids

from pursue_index.paths import repo_root
from pursue_index.scrape.manifest import load_manifest

_DATA = repo_root() / "data"


def current_manifest(last_known: Path, snapshots_dir: Path) -> Path:
    """The snapshot of the last-known sha, else the newest indexed snapshot."""
    words = last_known.read_text().split() if last_known.is_file() else []
    sha = words[0] if words else ""  # an empty file is no sha: the newest-snapshot fallback applies
    path = snapshots_dir / f"{sha}.json"
    if sha and path.is_file():
        return path
    index = snapshots_dir / "index.json"
    entries = json.loads(index.read_text()).get("snapshots", []) if index.is_file() else []
    for entry in sorted(entries, key=lambda e: e.get("fetched_at") or "", reverse=True):
        newest = snapshots_dir / Path(entry.get("filename") or "").name
        if newest.is_file() and newest.suffix == ".json":
            print(f"[r2-backlog] no snapshot for last-known sha {sha[:12] or '?'}; "
                  f"using the newest snapshot {newest.name}", file=sys.stderr)
            return newest
    raise ScopeError(f"no manifest snapshot for last-known sha {sha[:12] or '?'} in {snapshots_dir}")


def tranche_ids(diffs_dir: Path) -> dict[str, list[str]]:
    """``{sha12: card ids}`` for every tranche-diff on disk."""
    out: dict[str, list[str]] = {}
    for path in sorted(diffs_dir.glob("tranche-diff-*.json")):
        try:
            ids = tranche_card_ids(json.loads(path.read_text()))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ScopeError(f"malformed tranche-diff {path}: {_why(exc)}") from exc
        out[path.stem.removeprefix("tranche-diff-")] = ids
    return out


def _why(exc: Exception) -> str:
    return f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else 'invalid content'}"


def missing_by_tranche(
    cards: list[Any], registry: dict[str, list[dict[str, Any]]],
    tranches: dict[str, list[str]], asset_types: tuple[str, ...],
) -> dict[str, list[str]]:
    """``{sha12: card ids}`` of the listed cards each tranche names that have no row."""
    missing = {
        c.card_id for c in cards
        if c.asset_type in asset_types and c.asset_url
        and not rows_for_asset(registry.get(c.card_id), c.asset_url, c.asset_filename)
    }
    found = {sha12: sorted(missing.intersection(ids)) for sha12, ids in tranches.items()}
    return {sha12: ids for sha12, ids in found.items() if ids}


def merged_registry(paths: list[Path]) -> dict[str, list[dict[str, Any]]]:
    """Every row of every registry, by card_id: a row in any of them is present."""
    out: dict[str, list[dict[str, Any]]] = {}
    for path in paths:
        try:
            loaded = load_registry(path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ScopeError(f"malformed registry {path}: {_why(exc)}") from exc
        for cid, rows in loaded.items():
            out.setdefault(cid, []).extend(rows)
    return out


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry", type=Path, action="append", default=None,
        help="A registry whose rows count as present; repeatable (default: data/'s).",
    )
    parser.add_argument("--last-known-sha", type=Path, default=_DATA / "last-known-csv-sha.txt")
    parser.add_argument("--snapshots-dir", type=Path, default=_DATA / "manifests" / "snapshots")
    parser.add_argument("--tranche-diffs-dir", type=Path, default=_DATA / "tranche-diffs")
    parser.add_argument("--worklist-out", type=Path)
    parser.add_argument("--ledger", type=Path, default=None, help="Retry-failure ledger JSON.")
    parser.add_argument("--quarantine-after", type=int, default=3)
    parser.add_argument("--now", type=now_arg, default=None, help="The current UTC time, ISO-8601 (tests).")
    parser.add_argument("--probation-out", type=Path, default=None, help="Write the due card_ids here.")
    parser.add_argument("--record", action="store_true", help="Record a retry pass in --ledger.")
    parser.add_argument("--worklist", type=Path, help="With --record: the retried card ids.")
    parser.add_argument("--failed-in", type=Path, default=None, help="With --record: the archive run's --failed-out file.")
    parser.add_argument("--manifest", type=Path, default=None, help="With --record: the manifest.")
    parser.add_argument(
        "--asset-types", default=("PDF", "IMG"),
        type=lambda v: tuple(t.strip().upper() for t in v.split(",") if t.strip()),
    )
    args = parser.parse_args(argv)
    args.registry = args.registry or [_DATA / "asset-bytes-registry.jsonl"]
    args.now = args.now or now_arg()
    if args.record and not (args.worklist and args.ledger and args.failed_in):
        parser.error("--record needs --worklist, --ledger and --failed-in")
    if not args.record and not args.worklist_out:
        parser.error("--worklist-out is required")
    return args


def _record(args: argparse.Namespace) -> int:
    try:
        ledger = load_ledger(args.ledger)
    except LedgerError as exc:
        print(f"[r2-backlog] ERROR: {exc}", file=sys.stderr)
        return 2
    try:
        failed_in = load_failed(args.failed_in)
    except LedgerError as exc:
        print(f"[r2-backlog] ERROR: {exc}", file=sys.stderr)
        return 2
    if failed_in is None:  # the archive run exited before processing any card: charge nothing
        print("record: skipped (the archive run processed no cards)")
        return 0
    try:
        manifest_path = args.manifest or current_manifest(args.last_known_sha, args.snapshots_dir)
        cards = list(load_manifest(manifest_path).cards)
        registry = merged_registry(args.registry)
        worklist = [ln.strip() for ln in args.worklist.read_text().splitlines()
                    if ln.strip() and not ln.lstrip().startswith("#")]
    except (ScopeError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"[r2-backlog] ERROR: {exc}", file=sys.stderr)
        return 1
    urls = {c.card_id: str(c.asset_url) if c.asset_url else None for c in cards}
    covered = {
        c.card_id for c in cards
        if rows_for_asset(registry.get(c.card_id), c.asset_url, c.asset_filename)
    }
    new, failed, recovered, dropped = record_pass(
        ledger, worklist, set(failed_in), urls, covered, args.now)
    if new != ledger or args.ledger.is_file():
        save_ledger(args.ledger, new)
    print(f"failed={failed}\nrecovered={recovered}\ndropped={dropped}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.record:
        return _record(args)
    try:
        ledger = load_ledger(args.ledger)
    except LedgerError as exc:
        print(f"[r2-backlog] ERROR: {exc}", file=sys.stderr)
        return 2
    try:
        manifest_path = current_manifest(args.last_known_sha, args.snapshots_dir)
        try:
            cards = list(load_manifest(manifest_path).cards)
        except (OSError, ValueError, KeyError, TypeError) as exc:  # incl. JSON and schema errors
            raise ScopeError(f"malformed manifest {manifest_path}: {_why(exc)}") from exc
        found = missing_by_tranche(
            cards, merged_registry(args.registry), tranche_ids(args.tranche_diffs_dir),
            args.asset_types,
        )
    except (ScopeError, OSError, ValueError) as exc:
        print(f"[r2-backlog] ERROR: {exc}", file=sys.stderr)
        return 1
    ids = sorted({i for v in found.values() for i in v})
    urls = {c.card_id: str(c.asset_url) if c.asset_url else None for c in cards}
    held, due = split_held(ledger, ids, urls, args.quarantine_after, args.now)
    for sha12, tranche in found.items():
        print(f"[r2-backlog] tranche {sha12}: {len(tranche)} card(s) without a registry row",
              file=sys.stderr)
    for cid in held:
        print(warning_line(cid, effective_count(ledger, cid, urls.get(cid))), file=sys.stderr)  # not stdout: that is $GITHUB_OUTPUT
    ids = [i for i in ids if i not in held]  # due cards stay on the worklist
    _write(args, ids, due)
    print(f"count={len(ids)}\nquarantined={len(held)}\nprobation={len(due)}\nmanifest={manifest_path}\nworklist={args.worklist_out}")
    return 0


def _write(args: argparse.Namespace, ids: list[str], due: list[str]) -> None:
    """The worklist, and the due card_ids when ``--probation-out`` is given."""
    for path, cards in ((args.worklist_out, ids), (args.probation_out, due)):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(f"{i}\n" for i in cards))


if __name__ == "__main__":
    sys.exit(main())
