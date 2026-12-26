"""The ship interpreter in autopilot tests: a stand-in file and its probe.

The engine checks the ship interpreter (``tranche_autopilot.ship_python``) by
running ``<python> -c ...`` through the runner; ``FakeRunner`` answers that
probe with ``ship_pkg``, so the stand-in never runs.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path


def make_ship_python(tmp_path: Path) -> Path:
    """An executable stand-in for the ship interpreter; the runner answers its probe."""
    python = tmp_path / "ship-venv" / "bin" / "python"
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_text("#!/bin/sh\nexit 99\n")
    python.chmod(0o755)
    return python


def is_probe(argv: Sequence[str]) -> bool:
    """The engine's import probe of the ship interpreter (``<python> -c ...``)."""
    return bool(argv) and argv[0] != "git" and list(argv[1:2]) == ["-c"]
