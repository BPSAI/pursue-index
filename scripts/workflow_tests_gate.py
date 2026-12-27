#!/usr/bin/env python3
"""Run one dependency-free workflow test file; warn instead of failing on a
data-only pull request (gate-registry row 20, release-gate 4f/4g).

    workflow_tests_gate.py <test file>

Env (set by the release-gate step): GATE_EVENT, GATE_BASE_SHA, GATE_HEAD_SHA.
The path rule is ``scripts/workflow_tests_mode.py`` read from the BASE commit
(``git show``) into a temp file and run isolated, so a pull request cannot
edit the rule to warn itself. Anything unexpected blocks: not a pull request,
a base with no copy of the rule, a diff that cannot be computed, output that
is not exactly ``warn``.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RULE = "scripts/workflow_tests_mode.py"
SHA_RE = re.compile(r"[0-9a-f]{40}")
REPO = Path.cwd()  # the runner starts every command at the repository root


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=cwd,
                          capture_output=True, check=False)


def decide_mode(cwd: Path, event: str | None, base: str | None, head: str | None) -> str:
    """``warn`` only for a pull request whose diff the base's rule calls data."""
    if event != "pull_request" or not base or not head:
        return "block"
    if not (SHA_RE.fullmatch(base) and SHA_RE.fullmatch(head)):
        return "block"  # only full lowercase object ids reach git
    rule = _git(cwd, "show", f"{base}:{RULE}")
    diff = _git(cwd, "diff", "--no-renames", "--name-only", "-z", f"{base}...{head}")
    if rule.returncode != 0 or diff.returncode != 0 or not diff.stdout:
        return "block"
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "workflow_tests_mode_base.py"
        script.write_bytes(rule.stdout)
        out = subprocess.run([sys.executable, "-I", str(script)], input=diff.stdout,
                             capture_output=True, check=False, cwd=tmp)
    return "warn" if out.returncode == 0 and out.stdout.strip() == b"warn" else "block"


def run_tests(target: str) -> int:
    return subprocess.run([sys.executable, "-m", "pytest", target, "-v"], cwd=REPO,
                          check=False).returncode


def main(argv: list[str], env: dict[str, str]) -> int:
    if len(argv) != 1:
        print("usage: workflow_tests_gate.py <test file>", file=sys.stderr)
        return 2
    target = argv[0]
    rc = run_tests(target)
    if rc == 0:
        return 0
    mode = decide_mode(REPO, env.get("GATE_EVENT"), env.get("GATE_BASE_SHA"),
                       env.get("GATE_HEAD_SHA"))
    if mode == "warn":
        print(f"WARN: workflow-tests: {target} failed on a data-only diff; "
              "not blocking this release or finds PR")
        print(f"::warning title=workflow-tests::{target} failed on a data-only diff")
        return 0
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], dict(os.environ)))
