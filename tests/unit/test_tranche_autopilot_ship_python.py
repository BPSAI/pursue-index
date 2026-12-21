"""The ship interpreter: ship-ready runs under ``--ship-python``, never the engine's own.

``scripts/check_ship_env.py`` (ship-ready's first row) refuses any PYTHONPATH
and any ``pursue_index`` that is not the checkout's own ``src/pursue_index``.
The engine runs from the host's installed venv with its own source on
PYTHONPATH, so ship-ready gets its own interpreter and an environment without
the import variables; a missing or wrong interpreter stops the run (exit 40)
before any step runs.
"""

from __future__ import annotations

import os
from pathlib import Path

from pursue_index.tranche_autopilot import ExitCode
from pursue_index.tranche_autopilot.runner import CommandResult
from tests.support.autopilot_fakes import (
    FakeRunner,
    is_probe,
    make_checkout,
    make_ship_python,
    receipt,
    run_engine,
    steps_by_name,
)
from tests.support.autopilot_gate_fakes import gate_entry

_IMPORT_VARS = ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE")
_TODAY = {"PYTHONPATH": "/engine/src", "PYTHONHOME": "/h", "PYTHONSTARTUP": "/s.py",
          "PYTHONUSERBASE": "/u"}


def _call(runner: FakeRunner, entry: str) -> tuple[list[str], dict[str, str]]:
    for argv, env in zip(runner.calls, runner.envs, strict=True):
        if gate_entry(argv) == entry:
            return argv, dict(env or {})
    raise AssertionError(f"no {entry} call")


def _refused_before_any_step(runner: FakeRunner, doc: dict, code: int) -> None:
    assert code == ExitCode.PRECONDITION == 40
    assert doc["outcome"] == "precondition-missing"
    assert runner.release_calls() == []
    assert all(s["status"] == "not-run" for s in doc["steps"])


def test_ship_ready_runs_under_the_ship_interpreter_without_import_vars(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    code, doc = run_engine(tmp_path, repo, runner, env=_TODAY)
    assert code == ExitCode.DONE, doc["message"]
    argv, env = _call(runner, "ship-ready")
    assert argv[0] == str(make_ship_python(tmp_path))
    assert argv[1] == "scripts/run_gates.py"
    assert not set(_IMPORT_VARS) & set(env)
    assert env["PURSUE_REPO_ROOT"] == str(repo)
    assert str(make_ship_python(tmp_path)) in steps_by_name(doc)["ship-ready"]["command"]


def test_every_other_step_keeps_its_environment(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    run_engine(tmp_path, repo, runner, env=_TODAY)
    argv, env = _call(runner, "storage-verify")
    assert argv[0] == "python" and env["PYTHONPATH"] == "/engine/src"
    promote = next(e for a, e in zip(runner.calls, runner.envs, strict=True)
                   if a == ["pursue", "ingest", "run", "--tranche", a[-1]])
    assert promote is not None and promote["PYTHONPATH"] == "/engine/src"


def test_the_probe_runs_the_interpreter_with_no_import_vars(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    run_engine(tmp_path, repo, runner, env=_TODAY)
    probes = [(a, e) for a, e in zip(runner.calls, runner.envs, strict=True) if is_probe(a)]
    assert len(probes) == 1
    argv, env = probes[0]
    assert argv[0] == str(make_ship_python(tmp_path))
    assert not set(_IMPORT_VARS) & set(env or {})


def test_no_ship_interpreter_stops_with_40_before_any_step(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    code, doc = run_engine(tmp_path, repo, runner, ship_python=None)
    _refused_before_any_step(runner, doc, code)
    assert "--ship-python" in doc["message"]
    assert not any(is_probe(c) for c in runner.calls)


def test_a_ship_interpreter_from_another_checkout_stops_with_40(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.ship_pkg = tmp_path / "other" / "src" / "pursue_index"
    code, doc = run_engine(tmp_path, repo, runner)
    _refused_before_any_step(runner, doc, code)
    assert str(runner.ship_pkg) in doc["message"]
    assert str((repo / "src" / "pursue_index").resolve()) in doc["message"]
    assert "--ship-python" in doc["message"]


def test_a_ship_interpreter_that_cannot_import_stops_with_40(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.ship_probe = lambda a, c: CommandResult(
        1, "", "ModuleNotFoundError: No module named 'pursue_index'")
    code, doc = run_engine(tmp_path, repo, runner)
    _refused_before_any_step(runner, doc, code)
    assert "pursue_index" in doc["message"]


def test_a_missing_or_non_executable_ship_interpreter_stops_with_40(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    plain = tmp_path / "plain-file"
    plain.write_text("")
    os.chmod(plain, 0o644)
    for bad in (tmp_path / "no-such-python", plain, tmp_path, Path("relative/python")):
        runner = FakeRunner(repo)
        code, doc = run_engine(tmp_path, repo, runner, ship_python=bad)
        _refused_before_any_step(runner, doc, code)
        assert not any(is_probe(c) for c in runner.calls)
        assert "--ship-python" in doc["message"]


def test_the_cli_passes_the_ship_interpreter_as_an_absolute_unresolved_path(
        tmp_path: Path, monkeypatch) -> None:
    from typer.testing import CliRunner

    from pursue_index.cli.commands import app
    from pursue_index.tranche_autopilot import engine

    captured = {}
    monkeypatch.setattr(engine, "run_autopilot", lambda cfg: captured.setdefault("cfg", cfg)
                        and int(ExitCode.DONE))
    link = tmp_path / "venv" / "bin" / "python"
    link.parent.mkdir(parents=True)
    link.symlink_to(make_ship_python(tmp_path))
    monkeypatch.chdir(tmp_path)
    base = ["tranche", "autopilot", "--tranche", "ab" * 32,
            "--result", str(tmp_path / "r.json"), "--repo-root", str(tmp_path)]
    CliRunner().invoke(app, base)
    assert captured.pop("cfg").ship_python is None
    CliRunner().invoke(app, [*base, "--ship-python", "venv/bin/python"])
    assert captured["cfg"].ship_python == link  # absolute, symlink kept
