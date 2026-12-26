"""The git calls around the isolated fetch: environment, config and ref reading.

``fetch_main`` runs a few git commands besides the fetch itself. They get the
same minimal environment as the fetch, the ref move turns off every setting
that can start a program, and the fetched ref is read through git so a packed
ref resolves as well as a loose one.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from pursue_index.tranche_autopilot.child_env import INDEX_SLUG, fetch_env
from pursue_index.tranche_autopilot.isolated_fetch import ORIGIN_MAIN, fetch_main
from tests.support.autopilot_fakes import FakeRunner, make_checkout, receipt

_SENTINEL = "PURSUE_TEST_LEAK_SENTINEL"
_BASE = {"PATH": os.environ["PATH"], "HOME": "/nonexistent-home", _SENTINEL: "1",
         "GIT_CONFIG_COUNT": "1"}


def _head(repo: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


def _ref_commands(runner: FakeRunner) -> list[tuple[list[str], dict[str, str] | None]]:
    return [(argv, env) for argv, env in zip(runner.calls, runner.envs, strict=True)
            if argv[0] == "git" and "fetch" not in argv]


def test_the_ref_commands_get_the_minimal_environment(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    done = fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    assert done.returncode == 0, done.stderr
    commands = _ref_commands(runner)
    assert any("update-ref" in argv for argv, _env in commands)
    allowed = set(fetch_env(_BASE, "x")) | {"GIT_DIR", "GIT_OBJECT_DIRECTORY"}
    for argv, env in commands:
        assert env is not None, argv
        assert set(env) <= allowed, (argv, sorted(set(env) - allowed))
        assert _SENTINEL not in env and "GIT_CONFIG_COUNT" not in env, argv
        assert env["HOME"] != _BASE["HOME"], argv
        assert env["GIT_CONFIG_GLOBAL"] == "/dev/null", argv


def test_the_ref_move_turns_off_hooks_and_fsmonitor(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    moves = [argv for argv, _env in _ref_commands(runner) if "update-ref" in argv]
    assert moves
    for argv in moves:
        settings = {argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "-c"}
        assert {"core.hooksPath=/dev/null", "core.fsmonitor=false"} <= settings, argv
        assert argv[-2:] == [ORIGIN_MAIN, _head(repo)], argv


class PackRefsAfterFetch(FakeRunner):
    """Leaves the fetched ref packed, not loose, in the fetch's git dir."""

    def _fetched(self, git_dir: Path) -> None:
        super()._fetched(git_dir)
        env = {**os.environ, "GIT_DIR": str(git_dir),
               "GIT_OBJECT_DIRECTORY": str(self.repo / ".git" / "objects")}
        subprocess.run(["git", "pack-refs", "--all"], cwd=git_dir, env=env, check=True,
                       capture_output=True)
        assert not (git_dir / ORIGIN_MAIN).exists()
        assert "refs/remotes/origin/main" in (git_dir / "packed-refs").read_text()


def test_a_packed_fetched_ref_still_moves_origin_main(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    subprocess.run(["git", "update-ref", "-d", ORIGIN_MAIN], cwd=repo, check=False,
                   capture_output=True)
    runner = PackRefsAfterFetch(repo)
    done = fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    assert done.returncode == 0, done.stderr
    resolved = subprocess.run(["git", "rev-parse", "--verify", ORIGIN_MAIN], cwd=repo,
                              check=True, capture_output=True, text=True).stdout.strip()
    assert resolved == _head(repo)
