"""``build_stamp.py restamp``: re-hash the bundle, keeping the stamp's builder commit and
intermediates pin.

Used by ``make finds-ready``, after the finds-only allowlist has shown that no code
changed since the builder commit, so that commit's code is still what built the bundle.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_stamp  # noqa: E402

COMMIT = "a" * 40
PIN = {"name": "intermediates-v1.2.tar.gz", "sha256": "c" * 64}


@pytest.fixture
def index(tmp_path: Path) -> Path:
    repo = tmp_path / "index"
    for rel, text in {"data/manifests/latest.json": "{}",
                      "web/public/llms-full.txt": "llms\n"}.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    return repo


def _stamp_path(repo: Path) -> Path:
    return repo / build_stamp.STAMP_PATH


def _seed(repo: Path, **extra) -> None:
    stamp = build_stamp.build(repo, COMMIT)
    stamp.update(extra)
    _stamp_path(repo).write_text(json.dumps(stamp, indent=1, sort_keys=True) + "\n")


def _restamp(repo: Path) -> int:
    return build_stamp.main(["restamp", "--root", str(repo)])


def test_restamp_rehashes_and_keeps_the_builder_commit_and_pin(index: Path) -> None:
    _seed(index, intermediates=PIN)
    (index / "web/public/llms-full.txt").write_text("llms, regenerated for a find\n")
    assert build_stamp.main(["verify", "--root", str(index), "--require"]) == 1
    assert _restamp(index) == 0
    stamp = json.loads(_stamp_path(index).read_text())
    assert stamp["builder_commit"] == COMMIT
    assert stamp["intermediates"] == PIN
    assert build_stamp.main(["verify", "--root", str(index), "--require"]) == 0


def test_restamp_without_a_pin_writes_none(index: Path) -> None:
    _seed(index)
    assert _restamp(index) == 0
    assert "intermediates" not in json.loads(_stamp_path(index).read_text())


def test_restamp_output_matches_write_for_the_same_inputs(index: Path) -> None:
    _seed(index)
    assert _restamp(index) == 0
    restamped = _stamp_path(index).read_bytes()
    assert build_stamp.main(["write", "--root", str(index), "--builder-commit", COMMIT]) == 0
    assert _stamp_path(index).read_bytes() == restamped


def test_restamp_refuses_without_a_stamp(index: Path, capsys) -> None:
    assert _restamp(index) == 1
    assert "no data/build-stamp.json" in capsys.readouterr().err


@pytest.mark.parametrize("over", [
    {"builder_commit": "HEAD"},
    {"schema": "other/v0"},
    {"intermediates": {"name": "../x.tar.gz", "sha256": "c" * 64}},
])
def test_restamp_refuses_a_malformed_stamp(index: Path, capsys, over: dict) -> None:
    _seed(index, intermediates=PIN)
    stamp = json.loads(_stamp_path(index).read_text())
    stamp.update(over)
    _stamp_path(index).write_text(json.dumps(stamp))
    before = _stamp_path(index).read_bytes()
    assert _restamp(index) == 1
    assert _stamp_path(index).read_bytes() == before
    assert "refused" in capsys.readouterr().err
