"""Carry the stored NTRS results over to the current manifest, offline.

``make rebuild-derivatives`` runs this before the stages that read the claims.
Results of unchanged cards are re-keyed to the new manifest; results of cards
that changed or left are dropped. Nothing is searched: cards still without a
result are counted, and ``pursue provenance ntrs`` (network) searches only those.

    python -m pursue_index.ntrs_carry
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pursue_index.catalogue_load import load_catalogue
from pursue_index.ntrs_record import carry_forward, is_comparable
from pursue_index.ntrs_source import OUTPUT_PATH, build_output, unresolved_nasa_rows, write_output
from pursue_index.paths import repo_root as _resolve_repo_root

__all__ = ["carry", "main"]


def carry(repo_root: Path) -> int:
    """Re-key the stored results to the current manifest; a file it cannot compare is left as it is."""
    path = repo_root / OUTPUT_PATH
    if not path.exists():
        print("ntrs-carry: no stored NTRS results")
        return 0
    stored = json.loads(path.read_text())
    manifest = json.loads((repo_root / "data" / "manifests" / "latest.json").read_text())
    if not is_comparable(stored, manifest):
        print(
            "ntrs-carry: the stored NTRS results do not record the cards they were made for; "
            "file left as it is. Run `pursue provenance ntrs` to search again"
        )
        return 0
    kept = carry_forward(stored, manifest)
    waiting = [key for key, _ in unresolved_nasa_rows(manifest, load_catalogue(repo_root).entries) if key not in kept]
    write_output(repo_root, build_output(manifest, list(kept.values()), stored.get("fetch", {}), len(waiting)))
    print(f"ntrs-carry: {len(kept)} of {len(stored['searches'])} stored result(s) kept")
    if waiting:
        print(f"  {len(waiting)} NASA row(s) not searched yet: run `pursue provenance ntrs`")
    return 0


def main() -> int:
    return carry(_resolve_repo_root())


if __name__ == "__main__":
    sys.exit(main())
