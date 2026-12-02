"""Notice for registry rows that changed a published card's sha.

``python scripts/poll_bytes_changed.py --start N`` reads the rows from index N of the registry
(the rows the archive step just appended), and files the notice for each changed pair on a
card in the committed manifest. Exit 1 if any notice could not be filed.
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

from _r2_registry import load_registry_rows

from pursue_index.bytes_changed_detect import changed_pairs
from pursue_index.bytes_changed_notice import NoticeError, Runner, emit_bytes_changed_notice
from pursue_index.paths import repo_root


def published_cards(manifest: Path) -> set[str]:
    data = json.loads(manifest.read_text())
    return {str(c["card_id"]) for c in data.get("cards", []) if c.get("card_id")}


def run(registry: Path, manifest: Path, start: int, run: Runner | None = None) -> int:
    rows = load_registry_rows(registry)
    failed = 0
    for card, pre, post, at in changed_pairs(rows, start, published_cards(manifest)):
        try:
            emit_bytes_changed_notice(card, pre, post, at, "poll", run=run)
        except NoticeError as exc:
            print(f"::error::bytes-changed notice failed for {card}: {exc}", flush=True)
            failed += 1
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--start", type=int, help="registry row index of the first new row")
    ap.add_argument("--count", action="store_true", help="print the registry's row count and exit")
    ap.add_argument("--registry", type=Path, default=repo_root() / "data" / "asset-bytes-registry.jsonl")
    ap.add_argument("--manifest", type=Path, default=repo_root() / "data" / "manifests" / "latest.json")
    args = ap.parse_args(argv)
    if args.count:
        print(len(load_registry_rows(args.registry)))
        return 0
    if args.start is None:
        ap.error("--start is required unless --count is given")
    return run(args.registry, args.manifest, args.start)


if __name__ == "__main__":
    sys.exit(main())
