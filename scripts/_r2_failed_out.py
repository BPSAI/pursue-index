"""``--failed-out`` for ``r2_archive_assets.py``: the cards a scoped run tried and failed."""

from __future__ import annotations

import json
from pathlib import Path


def add_failed_out_arg(parser) -> None:
    parser.add_argument(
        "--failed-out", type=Path, default=None,
        help="Scoped, non-dry runs that reach card processing write {\"failed\": [card_id, ...]} "
        "here (cards whose fetch failed; a refused host is not listed). No file on an early exit.",
    )


def write_failed_out(args, state) -> None:
    """Write the sorted fetch-failed card_ids; only a scoped, non-dry run does."""
    path = getattr(args, "failed_out", None)
    if path is None or args.dry_run or (args.worklist is None and args.tranche is None):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"failed": sorted(set(state.failed))}) + "\n")
