"""Print ``warn`` or ``block`` for the dependency-free workflow tests.

Gate-registry row 20 (release-gate 4f/4g): the tests that check workflow
scripts import nothing they should not. A failure there is a real broken
workflow when the pull request changes code or a workflow, so it blocks. When
the diff is release or finds data only (a release or finds PR) the failure is
not caused by that PR, so it warns.

Reads changed paths on stdin, NUL-separated (``git diff --name-only -z``) or
one per line. Prints ``warn`` only when EVERY path is data: under a data root
and with a data extension. This is an allowlist, so a new kind of path blocks
until it is added here. Everything else blocks: scripts/, src/, .github/,
gates/, tests/, Makefile, pyproject, worker/, web/ code (pages, components,
lib, the ``.ts`` loaders that sit beside web/src/data), docs/ and any
unlisted root. Empty input, a C-quoted path, an absolute path, a ``..``
component or undecodable bytes also block.

The workflow runs the BASE commit's copy of this file, so a pull request
cannot edit the rule to warn itself.
"""

from __future__ import annotations

import sys

# Deliberately different from SKIP_SAFE_PREFIXES in scripts/ci_code_paths_changed.py.
# That list skips the whole required pytest job; this one only downgrades the
# dependency-free workflow tests from block to warn. web/public/og/ and
# web/src/content/finds/ are data roots here but must not be skip-safe there,
# because the suite validates finds and OG content. Each file is loaded alone
# from the base commit, so neither may import the other's list.
# tests/unit/test_data_only_lists_differ.py pins these differences.
DATA_ROOTS = (
    "data/",
    "web/src/data/",
    "web/public/data/",
    "web/public/og/",
    "web/src/content/finds/",
)
DATA_FILES = {"web/public/llms.txt", "web/public/llms-full.txt"}
DATA_EXTS = (
    ".json", ".jsonl", ".csv", ".txt", ".md", ".mdx",
    ".png", ".jpg", ".jpeg", ".webp", ".avif",
)


def is_data(path: str) -> bool:
    if not path or path.startswith(('"', "/")) or ".." in path.split("/"):
        return False
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return False
    if path in DATA_FILES:
        return True
    return path.startswith(DATA_ROOTS) and path.lower().endswith(DATA_EXTS)


def classify(paths: list[str]) -> str:
    return "warn" if paths and all(is_data(p) for p in paths) else "block"


def main() -> int:
    data = sys.stdin.buffer.read().decode("utf-8", errors="surrogateescape")
    parts = data.split("\0") if "\0" in data else data.splitlines()
    print(classify([p.strip() for p in parts if p.strip()]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
