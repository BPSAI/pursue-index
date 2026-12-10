#!/usr/bin/env python3
"""Fail unless every path changed since the stamped build is a finds path.

A finds change sits on top of an already stamped build. This is a plain path
allowlist: it reads ``builder_commit`` from ``data/build-stamp.json`` and lists every
path that differs from that commit, whether committed, staged, unstaged, or untracked
and not gitignored. It exits 1, listing them, if any path falls outside:

- ``web/src/content/finds/`` (the entries)
- ``web/public/og/finds/`` (their OG images)
- ``web/public/llms.txt`` and ``web/public/llms-full.txt`` (regenerated from the finds)
- ``data/build-stamp.json``

A missing or unreadable stamp, a builder commit that is not a 40-hex sha, or a git
failure also exits 1. Repository only; no network.

Usage::

    python scripts/check_finds_only_change.py [--root DIR]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

STAMP_PATH = "data/build-stamp.json"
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


def _git_paths(root: Path, *args: str) -> set[str]:
    proc = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, check=False
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip() or "git failed"
        raise FindsCheckError(f"git {args[0]} failed: {detail}")
    return {p for p in proc.stdout.decode("utf-8").split("\0") if p}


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
    args = parser.parse_args(argv)
    try:
        base = builder_commit(args.root)
        changed = changed_paths(args.root, base)
    except FindsCheckError as exc:
        print(f"finds-only change: ERROR: {exc}", file=sys.stderr)
        return 1
    outside = sorted(p for p in changed if not is_allowed(p))
    if outside:
        print(f"finds-only change: {len(outside)} path(s) changed since builder commit "
              f"{base[:12]} are outside the finds allowlist:")
        print("\n".join(f"  {p}" for p in outside))
        print("finds-only change: FAILED (this is not a finds-only change; use the full release)")
        return 1
    print(f"finds-only change: OK ({len(changed)} path(s) changed since builder commit "
          f"{base[:12]}, all within the finds allowlist)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
