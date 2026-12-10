"""``make finds-ready``: the release checks for a finds-only change on a stamped build.

Order matters: the allowlist runs before any build step, the builders that read the
finds run next, the stamp is rewritten after the last write, the allowlist runs again
to catch a builder that wrote outside it, and the stamp is verified last.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")


def _make_n(target: str) -> list[str]:
    proc = subprocess.run(
        ["make", "--no-print-directory", "-n", target], cwd=ROOT,
        capture_output=True, text=True, check=False, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.splitlines()


def _index(lines: list[str], needle: str, start: int = 0) -> int:
    return next(i for i, ln in enumerate(lines) if i >= start and needle in ln)


def test_finds_ready_runs_its_steps_in_order():
    lines = _make_n("finds-ready")
    steps = [
        "scripts/check_finds_only_change.py --root . --public-ref 'origin/main'",
        "scripts/build_llms_txt.py",
        "scripts/build_finds_og_images.py",
        "npm run build",
        # gate-mirror, the finds gates ship-ready runs: a failing one stops the run
        # before the stamp is rewritten.
        "tests/unit/test_finds_citations.py",
        "tests/unit/test_finds_validator.py",
        "scripts/build_qc_coverage.py",
        "scripts/runbook_staleness_check.py",
        "scripts/build_stamp.py restamp --root .",
        "scripts/check_asset_budget.py",
        "scripts/check_finds_only_change.py --root . --public-ref 'origin/main'",
        "scripts/build_stamp.py verify --root . --require --public-ref 'origin/main'",
    ]
    at = -1
    for step in steps:
        at = _index(lines, step, at + 1)
    assert at == len(lines) - 1 or all("build_stamp.py" not in ln for ln in lines[at + 1:])


def test_finds_ready_never_records_a_build_commit_or_runs_the_full_rebuild():
    text = "\n".join(_make_n("finds-ready"))
    assert "pursue-build-commit" not in text
    assert "build_search_data.py" not in text
    assert "build_stamp.py write" not in text


def test_rebuild_derivatives_still_runs_the_same_llms_and_og_lines():
    lines = _make_n("rebuild-derivatives")
    assert any(ln.endswith("scripts/build_llms_txt.py 2>&1 | tail -1") for ln in lines)
    assert any(ln.endswith("scripts/build_finds_og_images.py 2>&1 | tail -1") for ln in lines)


def test_runbook_says_when_to_use_finds_ready():
    text = (ROOT / "docs/runbooks/ship-tranche.md").read_text(encoding="utf-8")
    assert "make finds-ready" in text
