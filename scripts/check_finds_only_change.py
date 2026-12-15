#!/usr/bin/env python3
"""Fail unless this branch changes only finds paths, on top of a published stamp.

A finds change sits on top of an already stamped build. This is a plain path
allowlist over the branch's own changes: the base is ``git merge-base HEAD <public
ref>`` (``origin/main`` by default), so code merged to main since the last full
release does not count against the branch. It lists every path that differs from that
base, whether committed, staged, unstaged, deleted, or untracked and not gitignored,
and exits 1, listing them, if any path falls outside:

- ``web/src/content/finds/`` (the entries)
- ``web/public/og/finds/`` (their OG images)
- ``web/public/llms.txt`` and ``web/public/llms-full.txt`` (regenerated from the finds)
- ``data/build-stamp.json``

Separately, the ``builder_commit`` in ``data/build-stamp.json`` must be an ancestor of
the public ref, so the stamp describes published code; if it is not, exit 1.

A missing or unreadable stamp, a builder commit that is not a 40-hex sha, a missing or
option-like public ref, or a git failure also exits 1. Repository only; no network.

Usage::

    python scripts/check_finds_only_change.py [--root DIR] [--public-ref REF]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

STAMP_PATH = "data/build-stamp.json"
DEFAULT_PUBLIC_REF = "origin/main"
ALLOWED_DIRS = ("web/src/content/finds/", "web/public/og/finds/")
ALLOWED_FILES = frozenset({
    "web/public/llms.txt", "web/public/llms-full.txt", STAMP_PATH,
})
_SHA1 = re.compile(r"[0-9a-f]{40}")


class FindsCheckError(Exception):
    """An input the check needs is missing or unreadable, so it cannot pass."""


def is_allowed(path: str) -> bool:
    return path in ALLOWED_FILES or path.startswith(ALLOWED_DIRS)


def builder_commit(root: Path) -> str:
    try:
        commit = json.loads((root / STAMP_PATH).read_text(encoding="utf-8")).get("builder_commit")
    except (OSError, json.JSONDecodeError, AttributeError) as exc:
        raise FindsCheckError(f"cannot read the builder commit from {STAMP_PATH}: {exc}") from exc
    if not isinstance(commit, str) or not _SHA1.fullmatch(commit):
        raise FindsCheckError(f"{STAMP_PATH} builder_commit is not a 40-hex commit sha")
    return commit


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)


def _git_failed(args: tuple[str, ...], proc: subprocess.CompletedProcess[bytes]) -> FindsCheckError:
    detail = proc.stderr.decode("utf-8", "replace").strip() or "git failed"
    return FindsCheckError(f"git {args[0]} failed: {detail}")


def _git_paths(root: Path, *args: str) -> set[str]:
    proc = _git(root, *args)
    if proc.returncode != 0:
        raise _git_failed(args, proc)
    return {p for p in proc.stdout.decode("utf-8").split("\0") if p}


def resolve_commit(root: Path, ref: str) -> str:
    """The commit ``ref`` names; refuses an option-like or unknown ref."""
    if not ref or ref.startswith("-"):
        raise FindsCheckError(f"public ref {ref!r} is not a ref")
    args = ("rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}")
    proc = _git(root, *args)
    sha = proc.stdout.decode("utf-8").strip()
    if proc.returncode != 0 or not _SHA1.fullmatch(sha):
        raise FindsCheckError(f"public ref {ref!r} does not name a commit here")
    return sha


def merge_base(root: Path, public: str) -> str:
    args = ("merge-base", "HEAD", public)
    proc = _git(root, *args)
    sha = proc.stdout.decode("utf-8").strip()
    if proc.returncode != 0 or not _SHA1.fullmatch(sha):
        raise FindsCheckError("HEAD shares no history with the public ref")
    return sha


def is_ancestor(root: Path, commit: str, public: str) -> bool:
    args = ("merge-base", "--is-ancestor", commit, public)
    proc = _git(root, *args)
    if proc.returncode in (0, 1):
        return proc.returncode == 0
    raise _git_failed(args, proc)


def changed_paths(root: Path, base: str) -> set[str]:
    """Paths that differ from ``base``: commits since it, the index, the working tree,
    and untracked files that are not ignored."""
    return (
        _git_paths(root, "diff", "--name-only", "-z", "--no-renames", base, "HEAD", "--")
        | _git_paths(root, "diff", "--name-only", "-z", "--no-renames", "HEAD", "--")
        | _git_paths(root, "ls-files", "-z", "--others", "--exclude-standard")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--public-ref", default=DEFAULT_PUBLIC_REF)
    args = parser.parse_args(argv)
    ref = args.public_ref
    try:
        builder = builder_commit(args.root)
        public = resolve_commit(args.root, ref)
        published = is_ancestor(args.root, builder, public)
        base = merge_base(args.root, public)
        changed = changed_paths(args.root, base)
    except FindsCheckError as exc:
        print(f"finds-only change: ERROR: {exc}", file=sys.stderr)
        return 1
    if not published:
        print(f"finds-only change: FAILED: the stamp's builder commit {builder[:12]} "
              f"is not an ancestor of {ref}, so the stamp does not describe published code "
              "(use the full release)")
        return 1
    outside = sorted(p for p in changed if not is_allowed(p))
    if outside:
        print(f"finds-only change: {len(outside)} path(s) changed on this branch since its "
              f"merge-base {base[:12]} with {ref} are outside the finds allowlist:")
        print("\n".join(f"  {p}" for p in outside))
        print("finds-only change: FAILED (this is not a finds-only change; use the full release)")
        return 1
    print(f"finds-only change: OK ({len(changed)} path(s) changed on this branch since its "
          f"merge-base {base[:12]} with {ref}, all within the finds allowlist; builder commit "
          f"{builder[:12]} is on {ref})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
