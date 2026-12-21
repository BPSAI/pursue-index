"""Row 16 (D-100-E7): a stale llms.txt warns; a broken one still blocks.

`--check` run directly (and so under the runner) prints a WARN line and exits 0
for staleness. `--strict` keeps the old non-zero exit. A malformed provenance
line in a file that otherwise matches its render stays blocking. The ship-ready
plan regenerates the files before the stamp is written.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tests.unit.test_build_llms_txt_finds import _MDX, REPO, _root, _run

_PUBLIC = ("web", "public")


def _make_stale(root: Path) -> None:
    _run(root)
    mdx = root / "web" / "src" / "content" / "finds" / "a-find.mdx"
    mdx.write_text(_MDX.replace("the original quote", "the corrected quote"), encoding="utf-8")


def test_check_warns_and_exits_zero_on_a_stale_file(tmp_path):
    root = _root(tmp_path)
    _make_stale(root)
    result = _run(root, "--check")
    assert result.returncode == 0
    assert "WARN:" in result.stdout
    assert "llms-full.txt" in result.stdout


def test_strict_keeps_the_non_zero_exit_on_a_stale_file(tmp_path):
    root = _root(tmp_path)
    _make_stale(root)
    result = _run(root, "--check", "--strict")
    assert result.returncode == 1
    assert "WARN:" in result.stdout


def test_a_fresh_file_prints_no_warn(tmp_path):
    root = _root(tmp_path)
    _run(root)
    result = _run(root, "--check")
    assert result.returncode == 0
    assert "WARN:" not in result.stdout


def test_an_unreadable_manifest_still_blocks(tmp_path):
    root = _root(tmp_path)
    _run(root)
    (root / "data" / "manifest.json").write_text("{not json", encoding="utf-8")
    assert _run(root, "--check").returncode != 0


def test_a_missing_output_file_still_blocks(tmp_path):
    root = _root(tmp_path)
    _run(root)
    (root.joinpath(*_PUBLIC) / "llms.txt").unlink()
    assert _run(root, "--check").returncode != 0


def _plan(surface: str) -> list[str]:
    out = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "run_gates.py"), "--surface", surface,
         "--class", "all", "--dry-run"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout
    return out.splitlines()


def test_ship_ready_regenerates_llms_before_the_stamp():
    lines = _plan("ship-ready")
    regen = [i for i, ln in enumerate(lines) if "scripts/build_llms_txt.py 2>&1" in ln]
    stamp = [i for i, ln in enumerate(lines) if "build_stamp.py" in ln and " write" in ln
             or "build_stamp.py write" in ln]
    assert regen, "ship-ready does not regenerate llms.txt"
    assert stamp, "ship-ready has no stamp step"
    assert max(regen) < min(stamp)


def test_registry_row_is_warn_with_a_blocking_split():
    from pursue_index.gates.registry import load_registry

    reg = load_registry(REPO / "gates" / "checks.yaml")
    rows = [r for r in reg.rows if "build_llms_txt.py --check" in r.cmd]
    assert sorted(r.cls for r in rows) == ["block", "warn"]
    block = next(r for r in rows if r.cls == "block")
    assert block.harm == "broken"
