"""One autopilot run computes its git child env once and hands it to every git call."""

from __future__ import annotations

from pathlib import Path

import pytest

from pursue_index.tranche_autopilot import engine
from pursue_index.tranche_autopilot.child_env import git_env
from tests.support.autopilot_fakes import FakeRunner, make_checkout, receipt, run_engine

_ENV = {"PURSUE_DATA_ROOT_MARK": "x"}


def _count_git_env(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    seen: list[object] = []

    def counting(env):
        seen.append(env)
        return git_env(env)

    monkeypatch.setattr(engine, "git_env", counting)
    return seen


def test_one_run_computes_the_git_env_once(tmp_path: Path,
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    seen = _count_git_env(monkeypatch)
    run_engine(tmp_path, repo, runner, env=_ENV)
    git_calls = [c for c in runner.calls if c[0] == "git"]
    assert len(git_calls) >= 3
    assert len(seen) == 1


def test_every_engine_git_call_gets_the_same_env(tmp_path: Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    seen = _count_git_env(monkeypatch)
    run_engine(tmp_path, repo, runner, env=_ENV)
    expected = git_env(seen[0])
    engine_git = [e for c, e in zip(runner.calls, runner.envs, strict=True) if c[0] == "git"][:3]  # the engine's own calls come first
    assert engine_git and all(e == expected for e in engine_git)
