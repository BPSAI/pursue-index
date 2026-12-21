"""The ship interpreter: the python that runs the ship-ready step.

``scripts/check_ship_env.py`` (ship-ready's first row) refuses a PYTHONPATH
and a ``pursue_index`` imported from anywhere but the checkout's own
``src/pursue_index``. The engine itself runs from the host's installed
package with its source on every child's PYTHONPATH, so ship-ready cannot
run under the engine's interpreter. The operator names one with
``--ship-python``: a virtualenv installed from the checkout (editable), kept
outside it. It is checked before any step runs.
"""

from __future__ import annotations

import stat
from collections.abc import Mapping
from pathlib import Path

from pursue_index.tranche_autopilot.gates import tail
from pursue_index.tranche_autopilot.runner import Runner

__all__ = ["probe_argv", "ship_python_problem"]

_PROBE = ("import pathlib, pursue_index; "
          "print(pathlib.Path(pursue_index.__file__).resolve().parent)")
_PROBE_TIMEOUT_S = 120
_EXEC_BITS = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH


def _fix(want: Path) -> str:
    return (f"fix: pass --ship-python <venv>/bin/python, an absolute path to a virtualenv "
            f"installed from this checkout (pip install -e .) and kept outside it, whose "
            f"pursue_index imports from {want} with no PYTHONPATH")


def probe_argv(python: Path) -> list[str]:
    """The import probe: the interpreter prints where its ``pursue_index`` lives."""
    return [str(python), "-c", _PROBE]


def _file_problem(python: Path | None) -> str | None:
    if python is None:
        return "no ship interpreter given"
    if not python.is_absolute():
        return f"ship interpreter {python} is not an absolute path"
    if not python.is_file() or not python.stat().st_mode & _EXEC_BITS:
        return f"ship interpreter {python} is not an executable file"
    return None


def ship_python_problem(runner: Runner, repo_root: Path, python: Path | None,
                        env: Mapping[str, str]) -> str | None:
    """Why ``python`` cannot run ship-ready for ``repo_root``, or None.

    ``env`` is the ship-ready environment (``child_env.ship_env``): the probe
    imports ``pursue_index`` exactly as ship-ready will, with no PYTHONPATH.
    """
    want = (repo_root / "src" / "pursue_index").resolve()
    problem = _file_problem(python)
    if problem is None:
        assert python is not None
        result = runner(probe_argv(python), cwd=repo_root, timeout=_PROBE_TIMEOUT_S, env=env)
        lines = result.stdout.strip().splitlines()
        if result.returncode != 0 or not lines:
            problem = (f"ship interpreter {python} cannot import pursue_index "
                       f"(exit {result.returncode}): {tail(result)}")
        elif Path(lines[-1]) != want:
            problem = (f"ship interpreter {python} imports pursue_index from {lines[-1]}, "
                       f"not this checkout's {want}")
    return f"{problem}; {_fix(want)}" if problem else None
