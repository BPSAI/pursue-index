"""The fetch's ref reads in the checkout name that checkout as a safe directory.

The fetch's environment ignores global git config, which drops any ``safe.directory`` entry
there; a checkout owned by another user would then fail every ref read. The reads in the
checkout pass ``-c safe.directory=<its path>`` for that call only, never ``*``.
"""

from __future__ import annotations

import os
from pathlib import Path

from pursue_index.tranche_autopilot.child_env import INDEX_SLUG
from pursue_index.tranche_autopilot.isolated_fetch import fetch_main
from tests.support.autopilot_fakes import FakeRunner, make_checkout, receipt

_BASE = {"PATH": os.environ["PATH"], "HOME": "/nonexistent-home"}


def _checkout_rev_parses(runner: FakeRunner) -> list[list[str]]:
    """The ``rev-parse`` calls that run in the checkout (not in the private git dir)."""
    return [
        argv
        for argv, env in zip(runner.calls, runner.envs, strict=True)
        if "rev-parse" in argv and not (env or {}).get("GIT_DIR")
    ]


def _settings(argv: list[str]) -> list[str]:
    return [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "-c"]


def test_the_checkout_ref_reads_carry_exactly_the_checkout_as_safe_directory(
    tmp_path: Path,
) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    done = fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    assert done.returncode == 0, done.stderr
    reads = _checkout_rev_parses(runner)
    assert len(reads) == 3, reads
    for argv in reads:
        assert f"safe.directory={repo}" in _settings(argv), argv


def test_no_call_names_a_wildcard_safe_directory(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    for argv in runner.calls:
        assert "safe.directory=*" not in argv, argv
        assert "safe.directory=*" not in _settings(argv), argv


def test_the_private_git_dir_read_does_not_get_the_checkout_as_safe_directory(
    tmp_path: Path,
) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    private = [
        argv
        for argv, env in zip(runner.calls, runner.envs, strict=True)
        if "rev-parse" in argv and (env or {}).get("GIT_DIR")
    ]
    assert private
    for argv in private:
        assert not any(s.startswith("safe.directory") for s in _settings(argv)), argv
