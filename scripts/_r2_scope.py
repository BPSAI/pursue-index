"""``--worklist`` / ``--tranche`` scope for ``r2_archive_assets.py``.

A scoped run archives only the named cards (intersected with ``--asset-types``). A
worklist is one card_id per line (``#`` comments and blank lines ignored); a tranche
is the card ids a ``tranche-diff-<sha12>.json`` names (new content, restored and
confirmed-rename rows, by ``new_card_id``). An unknown card id or a missing diff is
an error, never a silent skip. A ``--tranche`` run reads that tranche's own manifest
snapshot unless ``--manifest`` is given: a new tranche's cards are not in
``latest.json`` until it is ingested.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from _r2_ledger import LedgerError, add_probation_arg, load_probation

# The tranche-diff buckets whose rows carry bytes this tranche introduced.
TRANCHE_ID_BUCKETS = ("new_content", "restored_modified", "restored_unknown", "renames_confirmed")
_SHA12 = re.compile(r"^[0-9a-f]{12}$")


class ScopeError(ValueError):
    """A worklist or tranche scope that cannot be honoured."""


def add_scope_args(parser: argparse.ArgumentParser, diffs_dir: Path, snapshots_dir: Path) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--worklist", type=Path, default=None,
                       help="Archive only these card ids (one per line, # comments allowed).")
    group.add_argument("--tranche", type=str, default=None, metavar="SHA12",
                       help="Archive only the cards tranche-diff-<SHA12>.json names.")
    add_probation_arg(parser)  # the worklist's due quarantined cards (see _r2_ledger)
    parser.add_argument("--tranche-diffs-dir", type=Path, default=diffs_dir)
    parser.add_argument("--snapshots-dir", type=Path, default=snapshots_dir)
    parser.add_argument(
        "--require-credentials", action="store_true",
        help="Fail (exit 1) when R2 credentials or boto3 are missing; implied by a scope.",
    )


def check_scope_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """``parser.error`` on a scope that cannot combine with the other flags."""
    if is_scoped(args) and args.full_hash:
        parser.error("--worklist/--tranche cannot be combined with --full-hash")
    if args.probation is not None and not is_scoped(args):
        parser.error(
            "--probation needs --worklist or --tranche: it marks cards of a scoped retry, "
            "and an unscoped run has no failed-out file to charge them in; "
            "fix: pass the scope the listing produced; no bypass flag"
        )
    if args.probation is not None and args.full_hash:
        parser.error(
            "--probation cannot be combined with --full-hash: a probation failure is kept out "
            "of the failure count, which could let a complete-run record be written; "
            "fix: run the full hash without --probation; no bypass flag"
        )
    if args.tranche is not None and not _SHA12.match(args.tranche):
        parser.error("--tranche takes the 12-hex-digit tranche sha prefix")


def read_probation(args: argparse.Namespace) -> bool:
    """Replace ``args.probation`` (a path or None) with its card ids; False after an ERROR line."""
    try:
        args.probation = load_probation(args.probation) if args.probation else frozenset()
    except LedgerError as exc:
        print(f"[r2-archive] ERROR: {exc}", file=sys.stderr)
        return False
    return True


def is_scoped(args: argparse.Namespace) -> bool:
    return args.worklist is not None or args.tranche is not None


def read_worklist(path: Path) -> list[str]:
    try:
        text = path.read_text()
    except OSError as exc:
        raise ScopeError(f"cannot read worklist {path}: {exc}") from exc
    ids = (line.split("#", 1)[0].strip() for line in text.splitlines())
    return list(dict.fromkeys(i for i in ids if i))


def tranche_card_ids(diff: dict[str, Any]) -> list[str]:
    """The ``new_card_id`` of every row in the byte-bearing buckets, in diff order."""
    ids = (row.get("new_card_id") for b in TRANCHE_ID_BUCKETS for row in diff.get(b) or [])
    return list(dict.fromkeys(i for i in ids if i))


def load_tranche_diff(diffs_dir: Path, sha12: str) -> dict[str, Any]:
    path = diffs_dir / f"tranche-diff-{sha12}.json"
    if not path.is_file():
        raise ScopeError(f"no tranche diff at {path}")
    return json.loads(path.read_text())


def scope_ids(args: argparse.Namespace) -> list[str]:
    """The card ids the scope names (raises ``ScopeError``)."""
    if args.worklist is not None:
        return read_worklist(args.worklist)
    return tranche_card_ids(load_tranche_diff(args.tranche_diffs_dir, args.tranche))


def tranche_manifest(args: argparse.Namespace) -> Path:
    """The snapshot of the tranche's own CSV, which lists its new cards."""
    full = load_tranche_diff(args.tranche_diffs_dir, args.tranche).get("tranche_sha256") or ""
    path = args.snapshots_dir / f"{full}.json"
    if not full.startswith(args.tranche) or not path.is_file():
        raise ScopeError(f"no manifest snapshot for tranche {args.tranche} at {path}")
    return path


def apply_scope(cards: Iterable[Any], ids: list[str]) -> list[Any]:
    """The manifest rows whose card_id is in ``ids``; an id the manifest lacks raises."""
    cards = list(cards)
    unknown = sorted(set(ids) - {c.card_id for c in cards})
    if unknown:
        shown = ", ".join(unknown[:10]) + (" ..." if len(unknown) > 10 else "")
        raise ScopeError(f"{len(unknown)} scoped card id(s) not in the manifest: {shown}")
    wanted = set(ids)
    return [c for c in cards if c.card_id in wanted]


def load_cards(
    args: argparse.Namespace, default_manifest: Path, load_manifest: Callable[[Path], Any]
) -> tuple[Any, list[Any]]:
    """The manifest and the rows this run may touch: all of them, or the scoped cards.

    Sets ``args.manifest`` when it was not given (the tranche snapshot, else the default).
    """
    if args.manifest is None:
        args.manifest = tranche_manifest(args) if args.tranche else default_manifest
    manifest = load_manifest(args.manifest)
    if not is_scoped(args):
        return manifest, list(manifest.cards)
    ids = scope_ids(args)
    cards = apply_scope(manifest.cards, ids)
    typed = [c for c in cards if c.asset_type in args.asset_types]
    print(
        f"[r2-archive] scope: {len(ids)} card id(s) named; "
        f"{len(typed)} card row(s) of {','.join(args.asset_types)} in scope"
    )
    return manifest, cards
