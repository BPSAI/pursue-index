"""The fetch trusts no checkout it does not own, and says so plainly.

The fetch's environment ignores global git config, so a ``safe.directory`` entry there does
not apply. A checkout owned by another user is refused by git, and the fetch fails closed with
a message that names the checkout and says it is owned by another user. No call passes a
``safe.directory`` setting of its own.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from pursue_index.tranche_autopilot.child_env import INDEX_SLUG
from pursue_index.tranche_autopilot.isolated_fetch import fetch_main
from pursue_index.tranche_autopilot.runner import CommandResult
from tests.support.autopilot_fakes import FakeRunner, make_checkout, receipt

_BASE = {"PATH": os.environ["PATH"], "HOME": "/nonexistent-home"}


def _settings(argv: list[str]) -> list[str]:
    return [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "-c"]


class _OwnedByAnotherUser(FakeRunner):
    """git's refusal of a checkout owned by another user, on the checkout's first read."""

    def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float,
                 env: Mapping[str, str] | None = None) -> CommandResult:
        if "rev-parse" in argv and "--git-common-dir" in argv and not (env or {}).get("GIT_DIR"):
            self.calls.append(list(argv))
            self.envs.append(env)
            return CommandResult(
                128, "",
                f"fatal: detected dubious ownership in repository at '{cwd}'\n"
                "To add an exception for this directory, call:\n")
        return super().__call__(argv, cwd=cwd, timeout=timeout, env=env)


def test_no_call_names_a_safe_directory(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    done = fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    assert done.returncode == 0, done.stderr
    for argv in runner.calls:
        assert not any(s.startswith("safe.directory") for s in _settings(argv)), argv


def test_a_checkout_owned_by_another_user_fails_with_a_plain_message(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = _OwnedByAnotherUser(repo)
    done = fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    assert done.returncode != 0
    assert "owned by another user" in done.stderr
    assert str(repo) in done.stderr
    assert not any("fetch" in argv for argv in runner.calls), "no fetch after the refusal"


def test_any_other_unreadable_checkout_keeps_its_existing_message(tmp_path: Path) -> None:
    repo = tmp_path / "not-a-checkout"
    repo.mkdir()
    done = fetch_main(FakeRunner(repo), repo, INDEX_SLUG, _BASE, 30.0)
    assert done.returncode != 0
    assert "owned by another user" not in done.stderr
