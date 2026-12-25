"""``--drift-out PATH`` and ``--failed-out PATH`` for ``r2_archive_assets.py``: this run's drift triples, one per line.

Each line is ``<card_id> <previous sha> <new sha>``, space-separated, in the order the
run found them. A run with no drift writes an empty file. Writing it changes nothing
else about the run: exit code, registry rows, uploads and output are the same.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from pathlib import Path


def add_drift_out_arg(parser: argparse.ArgumentParser) -> None:
    """The ``--drift-out`` option."""
    parser.add_argument(
        "--drift-out",
        type=Path,
        default=None,
        help="Write this run's drift triples to this file, one "
        "'<card_id> <previous sha> <new sha>' line each (empty when there is none). "
        "Independent of --fail-on-drift; the exit code is unchanged.",
    )


def write_drift_out(path: Path | None, drift: Iterable[tuple[str, str, str]]) -> None:
    """Write ``drift`` to ``path``; nothing when ``path`` is None."""
    if path is None:
        return
    path.write_text("".join(f"{cid} {old} {new}\n" for cid, old, new in drift))


def add_failed_out_arg(parser: argparse.ArgumentParser) -> None:
    """The ``--failed-out`` option."""
    parser.add_argument(
        "--failed-out", type=Path, default=None,
        help="Scoped, non-dry runs that reach card processing write {\"failed\": [card_id, ...]} "
        "here (cards whose fetch failed or whose processing crashed; a card whose host is not "
        "approved is not listed). Written in a finally once card processing begins, even on a "
        "crash. No file on an early exit.",
    )


def write_failed_out(args, state) -> None:
    """Write the sorted fetch-failed card_ids; only a scoped, non-dry run does."""
    path = getattr(args, "failed_out", None)
    if path is None or args.dry_run or (args.worklist is None and args.tranche is None):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"failed": sorted(set(state.failed))}) + "\n")
