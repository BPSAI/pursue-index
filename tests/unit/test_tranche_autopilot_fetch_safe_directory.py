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

import pytest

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


_KEY = "safe.directory"


def _argv_names_safe_directory(argv: Sequence[str]) -> bool:
    """``-c safe.directory=..``, the joined ``-csafe.directory=..``, ``--config-env`` forms."""
    for i, arg in enumerate(argv):
        low = arg.lower()
        if arg == "-c" or arg == "--config-env":
            if i + 1 < len(argv) and argv[i + 1].lower().startswith(_KEY):
                return True
        elif (low.startswith("-c") and low[2:].startswith(_KEY)) or (
            low.startswith("--config-env=") and low.split("=", 1)[1].startswith(_KEY)
        ):
            return True
    return False


def _env_names_safe_directory(env: Mapping[str, str] | None) -> bool:
    """``GIT_CONFIG_KEY_n`` / ``GIT_CONFIG_VALUE_n`` or ``GIT_CONFIG_PARAMETERS`` naming it."""
    for name, value in (env or {}).items():
        if name == "GIT_CONFIG_PARAMETERS" and _KEY in value.lower():
            return True
        if name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")) and _KEY in value.lower():
            return True
    return False


def _names_safe_directory(argv: Sequence[str], env: Mapping[str, str] | None) -> bool:
    return _argv_names_safe_directory(argv) or _env_names_safe_directory(env)


def test_no_call_names_a_safe_directory(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    done = fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    assert done.returncode == 0, done.stderr
    assert runner.calls
    for argv, env in zip(runner.calls, runner.envs, strict=True):
        assert not any(s.startswith("safe.directory") for s in _settings(argv)), argv
        assert not _names_safe_directory(argv, env), (argv, env)


_ARGV = ["git", "-c", "core.hooksPath=/dev/null", "fetch", "origin", "main"]


def test_the_guard_passes_a_call_that_names_no_safe_directory() -> None:
    assert not _names_safe_directory(_ARGV, {"PATH": "/usr/bin", "GIT_CONFIG_COUNT": "1",
                                             "GIT_CONFIG_KEY_0": "core.x",
                                             "GIT_CONFIG_VALUE_0": "y"})


@pytest.mark.parametrize("argv", [
    ["git", "-c", "safe.directory=*", "fetch"],
    ["git", "-csafe.directory=*", "fetch"],
    ["git", "--config-env=safe.directory=SAFE_VAR", "fetch"],
    ["git", "--config-env", "safe.directory=SAFE_VAR", "fetch"],
    ["git", "-c", "SAFE.Directory=*", "fetch"],
])
def test_the_guard_catches_a_safe_directory_in_the_arguments(argv: list[str]) -> None:
    assert _names_safe_directory(argv, {})


@pytest.mark.parametrize("env", [
    {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*"},
    {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "a.b", "GIT_CONFIG_VALUE_0": "c",
     "GIT_CONFIG_KEY_1": "safe.directory", "GIT_CONFIG_VALUE_1": "*"},
    {"GIT_CONFIG_PARAMETERS": "'safe.directory=*'"},
])
def test_the_guard_catches_a_safe_directory_in_the_environment(env: dict[str, str]) -> None:
    assert _names_safe_directory(_ARGV, env)


@pytest.mark.parametrize("form", ["joined", "config-env", "key-env", "parameters-env"])
def test_a_safe_directory_added_to_a_call_fails_the_guard(tmp_path: Path, form: str) -> None:
    """Each form, injected into the fake runner's call, is seen by the guard."""
    repo = make_checkout(tmp_path, receipt())

    class _Injecting(FakeRunner):
        def __call__(self, argv: Sequence[str], *, cwd: Path, timeout: float,
                     env: Mapping[str, str] | None = None) -> CommandResult:
            done = super().__call__(argv, cwd=cwd, timeout=timeout, env=env)
            if argv[0] == "git" and "fetch" in argv:
                # Rewrite what was recorded for this call, as if it had been made so.
                seen, seen_env = list(argv), dict(env or {})
                if form == "joined":
                    seen.insert(1, "-csafe.directory=*")
                elif form == "config-env":
                    seen.insert(1, "--config-env=safe.directory=SAFE_VAR")
                elif form == "key-env":
                    seen_env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="safe.directory",
                                    GIT_CONFIG_VALUE_0="*")
                else:
                    seen_env["GIT_CONFIG_PARAMETERS"] = "'safe.directory=*'"
                self.calls[-1], self.envs[-1] = seen, seen_env
            return done

    runner = _Injecting(repo)
    fetch_main(runner, repo, INDEX_SLUG, _BASE, 30.0)
    assert any(_names_safe_directory(a, e) for a, e in zip(runner.calls, runner.envs, strict=True))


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
