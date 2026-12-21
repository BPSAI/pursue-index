"""GR3.2 (D-100-E7 row 12): a stale hardcoded count warns; other rules still block."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "runbook_staleness_check.py"


def _fixture(tmp_path: Path, readme: str, manifest: bool = True) -> Path:
    if manifest:
        d = tmp_path / "data" / "manifests"
        d.mkdir(parents=True)
        (d / "latest.json").write_text(
            json.dumps({"cards": [{"agency": "AARO"}], "csv_sha256": "ab", "source_url": "u"})
        )
    (tmp_path / "README.md").write_text(readme)
    return tmp_path


def _run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PURSUE_REPO_ROOT": str(root)}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], env=env, capture_output=True, text=True, cwd=root
    )


def test_stale_count_warns_and_exits_zero(tmp_path: Path) -> None:
    r = _run(_fixture(tmp_path, "We hold 158 cards.\n"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "WARN:" in r.stdout
    assert "README.md:1" in r.stdout


def test_stale_count_exits_nonzero_under_strict(tmp_path: Path) -> None:
    r = _run(_fixture(tmp_path, "We hold 158 cards.\n"), "--strict")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "README.md:1" in r.stdout


def test_a_non_count_hit_still_blocks_without_strict(tmp_path: Path) -> None:
    r = _run(_fixture(tmp_path, "Run `git push origin main` now.\n"))
    assert r.returncode == 1, r.stdout + r.stderr


def test_mixed_hits_block_and_still_list_the_count(tmp_path: Path) -> None:
    r = _run(_fixture(tmp_path, "158 cards.\nRun `git push origin main` now.\n"))
    assert r.returncode == 1
    assert "README.md:1" in r.stdout and "README.md:2" in r.stdout


def test_an_unreadable_manifest_still_fails(tmp_path: Path) -> None:
    r = _run(_fixture(tmp_path, "clean\n", manifest=False))
    assert r.returncode != 0


def test_clean_run_exits_zero(tmp_path: Path) -> None:
    r = _run(_fixture(tmp_path, "nothing stale\n"))
    assert r.returncode == 0
    assert "clean" in r.stdout
