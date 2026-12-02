"""Fail when a change set edits the test suite's own workflow or classifier.

Usage: ``suite_guard.py <changed-file>... --labels <label>...``

The files named below decide whether the test suite runs. A pull request that
changes either needs the ``suite-change-approved`` label. Exits 0 when the
change set is unrelated or the label is present, 1 otherwise.
"""

from __future__ import annotations

import argparse
import sys

PROTECTED = frozenset({
    ".github/workflows/tests.yml",
    "scripts/ci_code_paths_changed.py",
})
APPROVAL_LABEL = "suite-change-approved"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*")
    parser.add_argument("--labels", nargs="*", default=[])
    args = parser.parse_args(argv)
    touched = sorted(set(args.files) & PROTECTED)
    if touched and APPROVAL_LABEL not in args.labels:
        print(f"Changes to {', '.join(touched)} need the '{APPROVAL_LABEL}' label.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
