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

from pursue_index.tranche_autopilot.gates import run_entry, tail
from pursue_index.tranche_autopilot.outcome import AutopilotStopError, ExitCode
from pursue_index.tranche_autopilot.result import Step
from pursue_index.tranche_autopilot.runner import Runner

__all__ = ["file_problem", "os_error_problem", "probe_argv", "resolved_python",
           "run_ship_ready",
          "ship_python_problem"]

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


def _unlaunchable(python: Path, error_class: str) -> str:
    return f"--ship-python {python} cannot be launched ({error_class})"


def file_problem(python: Path | None) -> str | None:
    """Whether ``python`` is missing, relative, or lacks the exec bit --
    checked before any subprocess call, so a missing or non-executable
    interpreter never reaches a real launch attempt."""
    if python is None:
        return "no ship interpreter given"
    if not python.is_absolute():
        return f"--ship-python {python} is not an absolute path"
    try:
        if not python.is_file():
            return _unlaunchable(python, "FileNotFoundError")
        if not python.stat().st_mode & _EXEC_BITS:
            return _unlaunchable(python, "PermissionError")
    except OSError as exc:
        return os_error_problem(python, exc)
    return None


def resolved_python(python: Path) -> Path:
    """``python`` with its directory resolved, resolved once for probe and launch.

    The file name is kept: a virtualenv's ``bin/python`` is a symlink whose own
    resolution would leave the venv.
    """
    return python.parent.resolve() / python.name


def os_error_problem(python: Path, exc: OSError) -> str:
    """A launch failure ``file_problem`` missed: wrong executable format, a
    no-exec mount, ... -- whatever ``exc`` is, raised by the actual launch."""
    return _unlaunchable(python, type(exc).__name__)


def ship_python_problem(runner: Runner, repo_root: Path, python: Path | None,
                        env: Mapping[str, str]) -> str | None:
    """Why ``python`` cannot run ship-ready for ``repo_root``, or None.

    ``env`` is the ship-ready environment (``child_env.ship_env``): the probe
    imports ``pursue_index`` exactly as ship-ready will, with no PYTHONPATH.
    """
    want = (repo_root / "src" / "pursue_index").resolve()
    problem = file_problem(python)
    if problem is None:
        assert python is not None
        try:
            python = resolved_python(python)
            result = runner(probe_argv(python), cwd=repo_root, timeout=_PROBE_TIMEOUT_S, env=env)
        except OSError as exc:
            problem = os_error_problem(python, exc)
        else:
            lines = result.stdout.strip().splitlines()
            if result.returncode != 0 or not lines:
                problem = (f"ship interpreter {python} cannot import pursue_index "
                           f"(exit {result.returncode}): {tail(result)}")
            elif Path(lines[-1]) != want:
                problem = (f"ship interpreter {python} imports pursue_index from {lines[-1]}, "
                           f"not this checkout's {want}")
    return f"{problem}; {_fix(want)}" if problem else None


def run_ship_ready(runner: Runner, repo_root: Path, step: Step, env: Mapping[str, str],
                   timeout: float, warnings: list[dict[str, str]], python: Path) -> None:
    """Launch ship-ready's registry rows under ``python``.

    A launch failure (missing, not executable, or a launch-time ``OSError``
    ``file_problem`` missed) stops the run at precondition (40); a launched
    ship-ready that itself exits non-zero is still gate-failed (30), via
    ``run_entry`` unchanged.
    """
    problem = file_problem(python)
    if problem is None:
        try:
            python = resolved_python(python)
            run_entry(runner, repo_root, step, env, timeout, warnings, python=str(python))
            return
        except OSError as exc:
            problem = os_error_problem(python, exc)
    step.finish("failed", problem)
    raise AutopilotStopError(ExitCode.PRECONDITION, problem)
