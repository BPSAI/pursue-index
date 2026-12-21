"""``--mismatch-warn``: the post-merge check reports root drift as a warning.

Registry row ``registry-root-on-promote`` (D-100-E7 row 27): a root that does
not match the registry is backup state, so the post-merge job warns and stays
green. A missing or unreadable root file or registry is a broken checkout and
stays an error. Without the flag the script is unchanged (the daily verify).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import registry_root as rr  # noqa: E402
import verify_registry_root as vrr  # noqa: E402

_ROWS = [{"card_id": "a", "fetched_at": "2026-05-01T00:00:00Z"}]
_STALE = "00" * 32


def _setup(tmp_path: Path, stored: str | None) -> tuple[Path, Path, str]:
    registry = tmp_path / "registry.jsonl"
    registry.write_text("\n".join(json.dumps(r) for r in _ROWS) + "\n")
    actual, *_ = rr.compute_registry_root(registry)
    root = tmp_path / "registry-root.txt"
    if stored is not None:
        root.write_text(stored + "\n")
    return registry, root, actual


def _run(registry: Path, root: Path, *extra: str) -> int:
    return vrr.main(["--registry", str(registry), "--root", str(root),
                     "--signed-source", "", *extra])


def test_mismatch_warns_with_both_roots_and_exits_zero(
        tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    registry, root, actual = _setup(tmp_path, _STALE)
    assert _run(registry, root, "--mismatch-warn") == 0
    out = capsys.readouterr().out
    assert "::warning::" in out and "::error::" not in out
    assert f"expected={_STALE}" in out and f"actual={actual}" in out


def test_mismatch_without_the_flag_still_fails(
        tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    registry, root, _ = _setup(tmp_path, _STALE)
    assert _run(registry, root) == 1
    assert "::error::" in capsys.readouterr().out


def test_missing_root_file_stays_an_error_with_the_flag(tmp_path: Path) -> None:
    registry, root, _ = _setup(tmp_path, None)
    assert _run(registry, root, "--mismatch-warn") == 1


def test_missing_registry_stays_an_error_with_the_flag(tmp_path: Path) -> None:
    _, root, _actual = _setup(tmp_path, _STALE)
    assert _run(tmp_path / "absent.jsonl", root, "--mismatch-warn") == 1


def test_matching_root_still_exits_zero_with_the_flag(tmp_path: Path) -> None:
    _, root, actual = _setup(tmp_path, None)
    registry = tmp_path / "registry.jsonl"
    root.write_text(actual + "\n")
    assert _run(registry, root, "--mismatch-warn") == 0
