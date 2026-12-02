"""Fail when a change set edits the test suite's own workflow, its classifier or this guard.

Usage: ``suite_guard.py --changed-files <list-file> --labels <comma-separated labels>``

``<list-file>`` holds one changed path per line, so every path is read as a path
whatever it looks like. The files below decide whether the test suite runs; a pull
request that changes any of them needs the ``suite-change-approved`` label. Exits 0
when the change set is unrelated or the label is present, 1 otherwise, and 2 when the
change list can't be read.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROTECTED = frozenset({
    ".github/workflows/tests.yml",
    "scripts/ci_code_paths_changed.py",
    ".github/workflows/suite-guard.yml",
    "scripts/suite_guard.py",
})
APPROVAL_LABEL = "suite-change-approved"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--changed-files", type=Path, required=True)
    parser.add_argument("--labels", default="")
    parser.add_argument("--repo")  # interface stub (red): not used yet
    parser.add_argument("--pr")
    parser.add_argument("--gh", default="gh")
    args = parser.parse_args(argv)
    try:
        files = set(args.changed_files.read_text().splitlines())
    except OSError as exc:
        print(f"Cannot read the change list: {exc}")
        return 2
    labels = {label.strip() for label in args.labels.split(",")}
    touched = sorted(files & PROTECTED)
    if touched and APPROVAL_LABEL not in labels:
        print(f"Changes to {', '.join(touched)} need the '{APPROVAL_LABEL}' label.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
