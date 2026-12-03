"""The freshness fetch, run against a git dir the autopilot writes itself.

The checkout's config is checked (``fetch_target``) before the fetch, but git
would read that config again while fetching. So the fetch does not run in the
checkout: ``GIT_DIR`` is a fresh private directory holding only the minimal
config written here, and ``GIT_OBJECT_DIRECTORY`` is the checkout's object
store, so the fetched objects land in the checkout. The checkout's current
``origin/main`` and ``HEAD`` are written there as refs, so only new objects
are transferred. Afterwards the checkout's ``origin/main`` is moved to the
fetched commit with hooks off, and the fetch's ``FETCH_HEAD`` is copied into
the checkout, where the poll-freshness check reads its age.

A checkout that git can't serve this way (a sha256 object format, say) makes
the fetch fail, and the step fails closed.
"""

from __future__ import annotations

import re
import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path

from pursue_index.tranche_autopilot.child_env import fetch_argv, fetch_env
from pursue_index.tranche_autopilot.runner import CommandResult, Runner

__all__ = ["fetch_main"]

ORIGIN_MAIN = "refs/remotes/origin/main"
_SEED_HEAD = "refs/heads/main"
_SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_GIT_TIMEOUT = 120.0
_CONFIG = "[core]\n\trepositoryformatversion = 0\n\tbare = true\n"


def fetch_main(runner: Runner, repo: Path, slug: str, base_env: Mapping[str, str],
               timeout: float) -> CommandResult:
    """Fetch ``slug``'s main into ``repo``'s ``origin/main``.

    Returns the fetch's result, or the result of the first step that failed.
    """
    with tempfile.TemporaryDirectory(prefix="pursue-fetch-home-") as home:
        env = fetch_env(base_env, home)
        return _fetch_in(runner, repo, slug, env, timeout)


def _fetch_in(runner: Runner, repo: Path, slug: str, env: Mapping[str, str],
              timeout: float) -> CommandResult:
    common = _rev_parse(runner, repo, env, "--git-common-dir", safe_directory=repo)
    if common is None:
        return CommandResult(1, "", "cannot locate the checkout's git dir")
    common_dir = Path(common) if Path(common).is_absolute() else repo / common
    tips = {ORIGIN_MAIN: _sha(_rev_parse(runner, repo, env, "--verify", "--quiet", ORIGIN_MAIN,
                                         safe_directory=repo)),
            _SEED_HEAD: _sha(_rev_parse(runner, repo, env, "--verify", "--quiet", "HEAD",
                                        safe_directory=repo))}
    with tempfile.TemporaryDirectory(prefix="pursue-fetch-git-") as private:
        git_dir = Path(private)
        _write_git_dir(git_dir, tips, common_dir / "shallow")
        private_env = {**env, "GIT_DIR": private,
                       "GIT_OBJECT_DIRECTORY": str(common_dir / "objects")}
        fetched = runner(fetch_argv(slug), cwd=git_dir, timeout=timeout, env=private_env)
        if fetched.returncode != 0:
            return fetched
        # Through git, not the file: the ref may be packed rather than loose.
        sha = _sha(_rev_parse(runner, git_dir, private_env, "--verify", "--quiet", ORIGIN_MAIN))
        fetch_head = git_dir / "FETCH_HEAD"
        record = fetch_head.read_bytes() if fetch_head.is_file() else None
    if sha is None:
        return CommandResult(1, "", "the fetch left no main ref")
    moved = runner(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                    "update-ref", ORIGIN_MAIN, sha], cwd=repo, timeout=_GIT_TIMEOUT, env=env)
    if moved.returncode != 0:
        return moved
    if record is not None:
        (common_dir / "FETCH_HEAD").write_bytes(record)
    return fetched


def _rev_parse(runner: Runner, cwd: Path, env: Mapping[str, str], *args: str,
               safe_directory: Path | None = None) -> str | None:
    """One ``git rev-parse``. The fetch's environment ignores global git config, which drops
    any ``safe.directory`` entry there, so a read in the checkout names that one path for this
    call (``safe_directory``): the checkout only, never ``*``."""
    trust = ["-c", f"safe.directory={safe_directory}"] if safe_directory is not None else []
    result = runner(["git", *trust, "rev-parse", *args], cwd=cwd, timeout=_GIT_TIMEOUT, env=env)
    out = result.stdout.strip()
    return out if result.returncode == 0 and out else None


def _sha(value: str | None) -> str | None:
    return value if value is not None and _SHA.fullmatch(value) else None


def _write_git_dir(git_dir: Path, tips: Mapping[str, str | None], shallow: Path) -> None:
    """A bare git dir: the config above, a HEAD, and one loose ref per known tip."""
    (git_dir / "config").write_text(_CONFIG)
    (git_dir / "HEAD").write_text(f"ref: {_SEED_HEAD}\n")
    (git_dir / "objects").mkdir()
    (git_dir / "refs" / "heads").mkdir(parents=True)
    for ref, sha in tips.items():
        if sha is not None:
            path = git_dir / ref
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{sha}\n")
    if shallow.is_file():  # a shallow checkout's boundary, so history walks stop there
        shutil.copyfile(shallow, git_dir / "shallow")
