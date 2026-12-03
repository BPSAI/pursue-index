"""A too-short or conflicting override reason names the flag the user actually passed.

``ingest approve`` takes ``--behind-reason`` and ``--skip-audit-reason`` for the two overrides
and a shared ``--reason`` when exactly one override is set. Each message names the flag that
carried the text. The git, diff and rename steps are replaced so these run in-process.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from pursue_index.cli import ingest_cli, ingest_promote
from pursue_index.cli.commands import app

runner = CliRunner()

_SHA = "a1b2c3d4e5f6" + "0" * 52
_LONG_A = "poll commit reviewed by hand"
_LONG_B = "upstream host is offline today"


@pytest.fixture(autouse=True)
def _no_repo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(ingest_promote, "_resolve_root_or_exit", lambda: tmp_path)
    monkeypatch.setattr(ingest_promote, "refuse_if_behind", lambda *a, **k: None)
    monkeypatch.setattr(ingest_cli, "_load_diff_or_exit", lambda *a, **k: {"summary": {}})
    monkeypatch.setattr(ingest_cli, "_resolve_renames", lambda *a, **k: ([], [], []))


def _approve(tmp_path: Path, *extra: str):
    return runner.invoke(
        app,
        [
            "ingest", "approve", "--tranche", _SHA, "--note", "test approval",
            "--log", str(tmp_path / "approval-log.jsonl"),
            "--aliases", str(tmp_path / "aliases.json"),
            "--diff-dir", str(tmp_path / "diffs"),
            "--snapshots-dir", str(tmp_path / "snapshots"),
            *extra,
        ],
    )  # fmt: skip


def test_a_short_shared_reason_with_skip_audit_names_the_shared_flag(tmp_path: Path) -> None:
    result = _approve(tmp_path, "--skip-audit", "--reason", "short")
    assert result.exit_code == 2, result.output
    assert "--skip-audit needs --reason" in result.output
    assert "--skip-audit-reason" not in result.output


def test_a_short_own_reason_with_skip_audit_names_the_skip_audit_flag(tmp_path: Path) -> None:
    result = _approve(tmp_path, "--skip-audit", "--skip-audit-reason", "short")
    assert result.exit_code == 2, result.output
    assert "--skip-audit needs --skip-audit-reason" in result.output
    assert "--reason" not in result.output.replace("--skip-audit-reason", "")


def test_a_missing_reason_with_skip_audit_names_the_skip_audit_flag(tmp_path: Path) -> None:
    result = _approve(tmp_path, "--skip-audit")
    assert result.exit_code == 2, result.output
    assert "--skip-audit needs --skip-audit-reason" in result.output


def test_both_own_reasons_with_a_shared_one_name_the_shared_flag_to_remove(
    tmp_path: Path,
) -> None:
    result = _approve(
        tmp_path, "--allow-behind", "--skip-audit",
        "--behind-reason", _LONG_A, "--skip-audit-reason", _LONG_B, "--reason", _LONG_A,
    )  # fmt: skip
    assert result.exit_code == 2, result.output
    assert "remove --reason" in result.output
    assert "pass --behind-reason and --skip-audit-reason" not in result.output


def test_a_shared_reason_with_both_overrides_and_no_own_reasons_names_both_own_flags(
    tmp_path: Path,
) -> None:
    result = _approve(tmp_path, "--allow-behind", "--skip-audit", "--reason", _LONG_A)
    assert result.exit_code == 2, result.output
    assert "pass --behind-reason and --skip-audit-reason" in result.output


def test_behind_option_names_the_shared_flag_when_the_own_reason_is_empty() -> None:
    assert ingest_promote.behind_option("a shared reason", "") == "--reason"
    assert ingest_promote.behind_option("a shared reason", None) == "--reason"
    assert ingest_promote.behind_option("a shared reason", _LONG_A) == "--behind-reason"
    assert ingest_promote.behind_option(None, None) == "--behind-reason"


def test_allow_behind_with_an_empty_shared_reason_is_still_rejected(tmp_path: Path) -> None:
    result = _approve(tmp_path, "--allow-behind", "--reason", "")
    assert result.exit_code != 0, result.output
    assert "--reason must be at least 12 characters" in result.output


def test_an_empty_own_reason_falls_back_to_the_shared_flag_by_name(tmp_path: Path) -> None:
    result = _approve(tmp_path, "--skip-audit", "--skip-audit-reason", "", "--reason", "short")
    assert result.exit_code == 2, result.output
    assert "--skip-audit needs --reason" in result.output
