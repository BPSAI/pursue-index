"""``make ship-ready`` runs the registry's rows: a warn failure warns, a block failure stops.

A fixture checkout holds this repo's Makefile and runner, a stub ship-env
guard and a fixture registry, so the real recipe runs against rows whose
outcome the test picks.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_COPIED = ("Makefile", "scripts/run_gates.py", "scripts/_gate_plan.py",
           "scripts/_gate_record.py", "src/pursue_index/gates/registry.py",
           "src/pursue_index/tranche_autopilot/_redact.py")
# An outer make (ship-ready runs this suite) passes its variables down.
_LEAKED = ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "MAKELEVEL", "GNUMAKEFLAGS",
           "INTERMEDIATES_LABEL", "RUN_GATES", "GITHUB_ACTIONS")

_REGISTRY = """\
version: 1
checks:
  - id: ship-env
    cmd: make ship-env
    class: block
    harm: wrong
    reason: wrong interpreter
    reads: [interpreter]
    decision: D-100-E7 row 4
    surfaces: {{ship-ready: ship-env}}
  - id: notice
    cmd: '{warn_cmd}'
    class: warn
    reason: a completeness notice
    reads: [x]
    after: [ship-env]
    surfaces: {{ship-ready: notice}}
  - id: gate
    cmd: '{block_cmd}'
    class: block
    harm: broken
    reason: the site would break
    reads: [x]
    decision: D-100-E7 row 15
    after: [notice]
    surfaces: {{ship-ready: gate}}
  - id: after-gate
    cmd: 'touch {marker}'
    class: block
    harm: broken
    reason: runs last
    reads: [x]
    decision: D-100-E7 row 15
    after: [gate]
    surfaces: {{ship-ready: last}}
"""


def _checkout(tmp_path: Path, warn_cmd: str, block_cmd: str) -> Path:
    repo = tmp_path / "repo"
    for rel in _COPIED:
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, repo / rel)
    (repo / "scripts" / "check_ship_env.py").write_text("raise SystemExit(0)\n")
    (repo / "gates").mkdir()
    (repo / "gates" / "checks.yaml").write_text(_REGISTRY.format(
        warn_cmd=warn_cmd, block_cmd=block_cmd, marker=tmp_path / "after-gate-ran"))
    return repo


def _ship_ready(repo: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k not in _LEAKED}
    return subprocess.run(["make", "-C", str(repo), "ship-ready", f"PYTHON={sys.executable}"],
                          capture_output=True, text=True, env=env, timeout=120)


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_a_failing_warn_row_warns_and_ship_ready_passes(tmp_path: Path) -> None:
    out = _ship_ready(_checkout(tmp_path, warn_cmd="exit 3", block_cmd="true"))
    assert out.returncode == 0, out.stdout + out.stderr
    assert "WARN: notice: a completeness notice" in out.stdout
    assert "ship-ready: ALL GATES PASSED. Safe to commit." in out.stdout.splitlines()
    assert (tmp_path / "after-gate-ran").exists()


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_a_failing_block_row_stops_ship_ready(tmp_path: Path) -> None:
    out = _ship_ready(_checkout(tmp_path, warn_cmd="true", block_cmd="exit 5"))
    assert out.returncode != 0
    assert "FAIL: gate: the site would break (exit 5)" in out.stdout
    assert "ALL GATES PASSED" not in out.stdout
    assert not (tmp_path / "after-gate-ran").exists()
