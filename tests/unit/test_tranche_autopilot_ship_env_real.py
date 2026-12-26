"""The real ``scripts/check_ship_env.py`` passes the environment the engine
builds for ship-ready, run by a real interpreter whose ``pursue_index`` is this
checkout's own -- and refuses today's (engine-PYTHONPATH) environment.

The interpreter is a throwaway virtualenv (no pip, so it is quick) whose one
``.pth`` file puts this checkout's ``src`` first and the test interpreter's
site-packages after it for the dependencies. A ``.pth`` line only appends a
directory: the editable-install hook in those site-packages is not run, so
``pursue_index`` resolves to this checkout's ``src``. No PYTHONPATH anywhere.
"""

from __future__ import annotations

import os
import subprocess
import sys
import sysconfig
import venv
from pathlib import Path

import pytest

from pursue_index.tranche_autopilot.child_env import base_env, ship_env
from pursue_index.tranche_autopilot.runner import SubprocessRunner
from pursue_index.tranche_autopilot.ship_python import ship_python_problem

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "scripts" / "check_ship_env.py"


def _venv_with(tmp: Path, src: Path) -> Path:
    venv.EnvBuilder(with_pip=False, symlinks=True).create(tmp)
    python = tmp / "bin" / "python"
    purelib = subprocess.run(
        [str(python), "-c", "import sysconfig; print(sysconfig.get_paths()['purelib'])"],
        capture_output=True, text=True, check=True, env={}).stdout.strip()
    deps = sysconfig.get_paths()["purelib"]
    Path(purelib, "ship_src.pth").write_text(f"{src}\n{deps}\n")
    return python


@pytest.fixture(scope="module")
def ship_python(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _venv_with(tmp_path_factory.mktemp("ship-venv"), ROOT / "src")


def _engine_ship_env() -> dict[str, str]:
    """What the engine hands ship-ready: the CLI's base env (engine source on
    PYTHONPATH) plus PURSUE_REPO_ROOT, through ``ship_env``."""
    today = base_env(os.environ, str(Path(sys.modules["pursue_index"].__file__).parents[1]))
    return {**today, "PURSUE_REPO_ROOT": str(ROOT)}


def _check(python: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(python), str(CHECK), "--root", str(ROOT)], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=60, check=False)


def test_the_real_check_passes_the_ship_env(ship_python: Path) -> None:
    done = _check(ship_python, ship_env(_engine_ship_env()))
    assert done.returncode == 0, done.stderr


def test_the_real_check_refuses_todays_env(ship_python: Path) -> None:
    today = {**ship_env(_engine_ship_env()), "PYTHONPATH": _engine_ship_env()["PYTHONPATH"]}
    done = _check(ship_python, today)
    assert done.returncode == 2
    assert "PYTHONPATH is set" in done.stderr


def test_the_real_probe_accepts_this_checkouts_interpreter(ship_python: Path) -> None:
    env = ship_env(_engine_ship_env())
    assert ship_python_problem(SubprocessRunner(), ROOT, ship_python, env) is None


def test_the_real_probe_refuses_another_checkouts_interpreter(tmp_path: Path) -> None:
    other = tmp_path / "other" / "src"
    (other / "pursue_index").mkdir(parents=True)
    (other / "pursue_index" / "__init__.py").write_text("")
    python = _venv_with(tmp_path / "venv", other)
    problem = ship_python_problem(SubprocessRunner(), ROOT, python, ship_env(_engine_ship_env()))
    assert problem is not None
    assert str((other / "pursue_index").resolve()) in problem
