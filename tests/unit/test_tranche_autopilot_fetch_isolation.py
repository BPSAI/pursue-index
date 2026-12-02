"""The freshness fetch runs against a git dir the autopilot writes itself.

The checkout's config is checked before the fetch; the fetch itself never
reads it, so a key added after the check cannot reach the fetch. The fetched
objects land in the checkout's object store and its ``origin/main`` is then
moved to the fetched commit, so the comparison that follows reads it as before.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from pursue_index.poll_freshness import commits_behind_on_poll_paths
from pursue_index.tranche_autopilot import ExitCode
from pursue_index.tranche_autopilot.runner import CommandResult
from tests.support.autopilot_fakes import FakeRunner, make_checkout, receipt, run_engine


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def _is_fetch(argv: Sequence[str]) -> bool:
    return argv[0] == "git" and "fetch" in argv


def _with_path(env: Mapping[str, str] | None) -> dict[str, str]:
    return {**(env or {}), "PATH": os.environ["PATH"]}


class PlantDuringFetch(FakeRunner):
    """Adds a credential helper to the checkout once the check has passed, then
    records which credential keys git sees in the fetch's own cwd and env."""

    seen: str = ""

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float,
                 env: Mapping[str, str] | None = None) -> CommandResult:
        if _is_fetch(argv):
            _git(self.repo, "config", "credential.helper", "!touch planted-helper")
            shown = subprocess.run(
                ["git", "config", "--show-origin", "--get-regexp", r"^credential\."],
                cwd=cwd, env=_with_path(env), capture_output=True, text=True, check=False)
            self.seen = shown.stdout
        return super().__call__(argv, cwd=cwd, timeout=timeout, env=env)


def test_config_added_after_the_check_is_not_read_by_the_fetch(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = PlantDuringFetch(repo)
    code, _doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.DONE
    assert "planted-helper" not in runner.seen


class FetchFromLocalSource(FakeRunner):
    """Runs the real fetch, with the pinned URL swapped for a local repo."""

    def __init__(self, repo: Path, source: Path) -> None:
        super().__init__(repo)
        self.source = source

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float,
                 env: Mapping[str, str] | None = None) -> CommandResult:
        if not _is_fetch(argv):
            return super().__call__(argv, cwd=cwd, timeout=timeout, env=env)
        self.calls.append(list(argv))
        self.envs.append(env)
        local = ["git", "-c", "protocol.file.allow=always", *argv[1:-2], str(self.source),
                 argv[-1]]
        done = subprocess.run(local, cwd=cwd, env=_with_path(env), capture_output=True,
                              text=True, check=False, timeout=timeout)
        return CommandResult(done.returncode, done.stdout, done.stderr)


def _source(tmp_path: Path, repo: Path, touched: str) -> Path:
    """A clone of the checkout with one more commit on main touching ``touched``."""
    source = tmp_path / "source"
    subprocess.run(["git", "clone", "-q", str(repo), str(source)], check=True,
                   capture_output=True)
    _git(source, "checkout", "-q", "-b", "main")
    _git(source, "config", "user.email", "test@example.invalid")
    _git(source, "config", "user.name", "test")
    path = source / touched
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("new\n")
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "-m", "upstream")
    return source


def test_the_fetched_main_becomes_the_checkouts_origin_main(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    source = _source(tmp_path, repo, "README.md")
    code, doc = run_engine(tmp_path, repo, FetchFromLocalSource(repo, source),
                           behind=commits_behind_on_poll_paths)
    assert code == ExitCode.DONE, doc
    assert _git(repo, "rev-parse", "refs/remotes/origin/main") == _git(source, "rev-parse",
                                                                         "HEAD")


def test_a_fetched_poll_commit_still_supersedes_the_run(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    source = _source(tmp_path, repo, "data/tranche-diffs/new.json")
    code, doc = run_engine(tmp_path, repo, FetchFromLocalSource(repo, source),
                           behind=commits_behind_on_poll_paths)
    assert code == ExitCode.INELIGIBLE, doc
    assert doc["failed_step"] == "freshness-recheck"


def test_no_checkout_hook_sees_origin_main_move(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    marker = tmp_path / "hook-ran"
    hook = repo / ".git" / "hooks" / "reference-transaction"
    hook.write_text(f"#!/bin/sh\ncat >> '{marker}'\n")  # one line per ref it saw
    hook.chmod(0o755)
    source = _source(tmp_path, repo, "README.md")
    code, doc = run_engine(tmp_path, repo, FetchFromLocalSource(repo, source),
                           behind=commits_behind_on_poll_paths)
    assert code == ExitCode.DONE, doc
    # The release commit runs the checkout's hooks as before; the ref move does not.
    assert "refs/remotes/origin/main" not in (marker.read_text() if marker.exists() else "")
