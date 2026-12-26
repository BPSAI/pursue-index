"""``scripts/check_byte_history_verdicts.py``: warn-only list of byte changes with no verdict."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_byte_history_verdicts.py"

CARD = "7d1b50162c29378a"
A, B, C = "a" * 64, "b" * 64, "c" * 64


def _entry(sha: str, when: str) -> dict:
    return {"byte_sha256": sha, "fetched_at": when, "is_current": False}


def _write(tmp_path: Path, *, history: dict, verdicts=None, dispositions=None) -> dict[str, Path]:
    paths = {
        "history": tmp_path / "byte-history.json",
        "bundle": tmp_path / "verdict-bundle.json",
        "dispositions": tmp_path / "dispositions.jsonl",
    }
    paths["history"].write_text(json.dumps(history))
    paths["bundle"].write_text(json.dumps({
        "bundle_schema_version": 2,
        "verdicts": {
            cid: {"pre_byte_sha256": pre, "post_byte_sha256": post, "verdict": "false_positive"}
            for cid, (pre, post) in (verdicts or {}).items()
        },
    }))
    paths["dispositions"].write_text("".join(json.dumps(r) + "\n" for r in (dispositions or [])))
    return paths


def _run(paths: dict[str, Path]) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--byte-history", str(paths["history"]),
         "--verdict-bundle", str(paths["bundle"]), "--dispositions", str(paths["dispositions"])],
        capture_output=True, text=True, timeout=60, env=env,
    )


def _disposition(old: str, new: str) -> dict:
    return {"card_id": CARD, "old_sha256": old, "new_sha256": new,
            "disposition": "resave-content-verified", "reviewed_at": "2026-01-02",
            "evidence": "text compared page by page", "evidence_ref": "d" * 64, "ocr_from": old}


# Entries are newest first, as build_byte_history.mjs writes them.
CHANGED = {CARD: [_entry(B, "2026-02-01"), _entry(A, "2026-01-01")]}


def test_an_unverdicted_pair_is_listed(tmp_path: Path) -> None:
    out = _run(_write(tmp_path, history=CHANGED))
    assert out.returncode == 0, out.stderr
    assert f"NOTICE unverdicted byte change: {CARD} {A} {B}" in out.stdout.splitlines()
    assert out.stdout.splitlines()[-1] == "byte-history verdict notice: 1 uncovered pair(s)"


def test_an_exact_altered_verdict_covers_the_pair(tmp_path: Path) -> None:
    out = _run(_write(tmp_path, history=CHANGED, verdicts={CARD: (A, B)}))
    assert "NOTICE" not in out.stdout
    assert out.stdout.splitlines()[-1] == "byte-history verdict notice: 0 uncovered pair(s)"


def test_a_verdict_for_another_pair_does_not_cover(tmp_path: Path) -> None:
    out = _run(_write(tmp_path, history=CHANGED, verdicts={CARD: (A, C)}))
    assert f"NOTICE unverdicted byte change: {CARD} {A} {B}" in out.stdout


def test_a_disposition_covers_the_pair(tmp_path: Path) -> None:
    out = _run(_write(tmp_path, history=CHANGED, dispositions=[_disposition(A, B)]))
    assert "NOTICE" not in out.stdout
    assert out.stdout.splitlines()[-1] == "byte-history verdict notice: 0 uncovered pair(s)"


def test_equal_pre_and_post_sha_is_not_a_change(tmp_path: Path) -> None:
    history = {CARD: [_entry(A, "2026-02-01"), _entry(A, "2026-01-01")]}
    out = _run(_write(tmp_path, history=history))
    assert "NOTICE" not in out.stdout
    assert out.stdout.splitlines()[-1] == "byte-history verdict notice: 0 uncovered pair(s)"


def test_each_consecutive_pair_is_checked(tmp_path: Path) -> None:
    history = {CARD: [_entry(C, "2026-03-01"), _entry(B, "2026-02-01"), _entry(A, "2026-01-01")]}
    out = _run(_write(tmp_path, history=history, verdicts={CARD: (A, B)}))
    assert f"NOTICE unverdicted byte change: {CARD} {B} {C}" in out.stdout
    assert f"{CARD} {A} {B}" not in out.stdout
    assert out.stdout.splitlines()[-1] == "byte-history verdict notice: 1 uncovered pair(s)"


def test_exit_code_is_zero_with_notices(tmp_path: Path) -> None:
    assert _run(_write(tmp_path, history=CHANGED)).returncode == 0


SKIPPED = "NOTICE byte-history verdict check skipped"


@pytest.mark.parametrize("which", ["bundle", "history", "dispositions"])
def test_unreadable_input_is_one_notice_and_exit_zero(tmp_path: Path, which: str) -> None:
    paths = _write(tmp_path, history=CHANGED)
    paths[which].write_text("{not json" if which != "dispositions" else "not json\n")
    out = _run(paths)
    assert out.returncode == 0
    assert [ln for ln in out.stdout.splitlines() if ln.startswith(SKIPPED)] != []


def test_a_malformed_entry_is_one_notice_and_exit_zero(tmp_path: Path) -> None:
    paths = _write(tmp_path, history={"a" * 16: ["not-an-entry", 7]})
    out = _run(paths)
    assert out.returncode == 0
    assert out.stdout.count(SKIPPED) == 1
    assert "Traceback" not in out.stderr


def test_a_card_id_is_escaped_on_print(tmp_path: Path) -> None:
    bad = "::warning::x\nNOTICE forged%"
    history = {bad: CHANGED[next(iter(CHANGED))]}
    out = _run(_write(tmp_path, history=history))
    assert out.returncode == 0
    notice = [ln for ln in out.stdout.splitlines() if ln.startswith("NOTICE unverdicted")]
    assert len(notice) == 1
    assert "%0A" in notice[0] and "%25" in notice[0]
    assert not any(ln.startswith("::") for ln in out.stdout.splitlines())
    assert not any(ln.startswith("NOTICE forged") for ln in out.stdout.splitlines())


def test_nothing_is_written(tmp_path: Path) -> None:
    paths = _write(tmp_path, history=CHANGED)
    def snap():
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*")}
    before = snap()
    assert _run(paths).returncode == 0
    assert snap() == before


def _recipe_lines() -> list[str]:
    out = subprocess.run(["make", "-C", str(ROOT), "-n", "rebuild-derivatives", "PYTHON=python3"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return [ln for ln in out.stdout.splitlines() if ln.strip()]


def test_rebuild_derivatives_runs_the_notice_right_after_byte_history() -> None:
    lines = _recipe_lines()
    built = next(i for i, ln in enumerate(lines) if "build_byte_history.mjs" in ln)
    assert "check_byte_history_verdicts.py" in lines[built + 1]
    assert "tail" not in lines[built + 1]


def test_the_notice_can_never_fail_the_recipe() -> None:
    """It informs, never gates: even an import error or a crash leaves make running."""
    text = (ROOT / "Makefile").read_text()
    call = next(ln for ln in text.splitlines() if "check_byte_history_verdicts.py" in ln)
    assert call.rstrip().endswith("|| true")


def test_ship_ready_runs_rebuild_derivatives() -> None:
    from tests.support.gate_runner import planned_ids

    ids = planned_ids("ship-ready")
    assert "rebuild-derivatives" in ids
    # The verdicts notice runs inside that target, so it shares its command.
    assert ids.index("byte-history-verdicts") == ids.index("rebuild-derivatives") + 1
