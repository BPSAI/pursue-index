"""``--drift-out PATH`` for ``r2_archive_assets.py``: this run's drift triples, one per line.

Each line is ``<card_id> <previous sha> <new sha>``, space-separated, in the order the
run found them. A run with no drift writes an empty file. Writing it changes nothing
else about the run: exit code, registry rows, uploads and output are the same.
"""

from __future__ import annotations

import argparse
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
