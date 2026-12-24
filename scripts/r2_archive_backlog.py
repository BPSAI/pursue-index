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
    parser.add_argument("--worklist-out", type=Path, required=True)
    parser.add_argument(
        "--asset-types", default=("PDF", "IMG"),
        type=lambda v: tuple(t.strip().upper() for t in v.split(",") if t.strip()),
    )
    args = parser.parse_args(argv)
    args.registry = args.registry or [_DATA / "asset-bytes-registry.jsonl"]
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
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
    for sha12, tranche in found.items():
        print(f"[r2-backlog] tranche {sha12}: {len(tranche)} card(s) without a registry row",
              file=sys.stderr)
    args.worklist_out.parent.mkdir(parents=True, exist_ok=True)
    args.worklist_out.write_text("".join(f"{i}\n" for i in ids))
    print(f"count={len(ids)}\nmanifest={manifest_path}\nworklist={args.worklist_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
