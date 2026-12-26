"""``ingest approve``/``ingest run`` refuse a checkout behind the poller
(R7C.4, acceptance criterion 4).

Release 7 shipped from a main checkout six poll commits behind
``origin/main``: the approval gate had no way to notice its own
tranche-diff/snapshot inputs were stale. These tests pin the fix end to
end through the Typer commands, using a real git fixture (clone + a
divergent ``origin/main``) rather than mocking ``pursue_index.poll_freshness``
directly -- that module already has its own unit tests
(``test_poll_freshness.py``); this file is about the CLI wiring.
"""

from __future__ import annotations

import getpass
import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pursue_index import paths
from pursue_index.cli.commands import app

runner = CliRunner()

_SHA = "a1b2c3d4e5f6" + "0" * 52  # 64 hex chars


def _run(args: list[str], cwd: Path) -> None:
    subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True)


def _git_init_with_commit(root: Path) -> None:
    """A git repo that also *looks like* a pursue-index checkout, so
    ``pursue_index.paths.repo_root()``'s cwd-detection picks IT (and not
    this test's own checkout) once the test chdirs into it."""
    root.mkdir(parents=True, exist_ok=True)
    _run(["git", "init", "-q", "-b", "main"], root)
    _run(["git", "config", "user.email", "test@example.com"], root)
    _run(["git", "config", "user.name", "Test"], root)
    (root / "pyproject.toml").write_text("[project]\nname = 'pursue-index'\n")
    package_dir = root / "src" / "pursue_index"
    package_dir.mkdir(parents=True, exist_ok=True)
    (package_dir / "__init__.py").write_text("")
    (root / "data").mkdir(parents=True, exist_ok=True)
    (root / "data" / "last-known-csv-sha.txt").write_text("initial\n")
    _run(["git", "add", "-A"], root)
    _run(["git", "commit", "-q", "-m", "initial"], root)


def _write_diff_artifact(repo_root: Path) -> None:
    diff_dir = repo_root / "data" / "tranche-diffs"
    diff_dir.mkdir(parents=True, exist_ok=True)
    (diff_dir / f"tranche-diff-{_SHA[:12]}.json").write_text(
        json.dumps({
            "tranche_sha256": _SHA,
            "summary": {"new_content": 0},
            "renames_confirmed": [],
            "new_content": [],
            "quarantined": [],
            "restored_unchanged": [],
            "restored_modified": [],
            "field_only_changes": [],
        }),
        encoding="utf-8",
    )


def _approve_args(repo_root: Path, *, extra: list[str] | None = None,
                  reason: bool = True) -> list[str]:
    # --skip-audit takes --skip-audit-reason; reason=False drops it.
    args = [
        "ingest", "approve",
        "--tranche", _SHA,
        "--note", "test approval",
        "--skip-audit", *(["--skip-audit-reason", "fixture approval: no live audit"] if reason else []),
        "--log", str(repo_root / "data" / "tranche-approval-log.jsonl"),
        "--aliases", str(repo_root / "data" / "card-aliases.json"),
        "--diff-dir", str(repo_root / "data" / "tranche-diffs"),
        "--snapshots-dir", str(repo_root / "data" / "manifests" / "snapshots"),
    ]
    return args + (extra or [])


@pytest.fixture
def behind_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clone whose local ``origin/main`` carries one poll-path commit the
    clone's own ``HEAD`` lacks."""
    origin = tmp_path / "origin"
    _git_init_with_commit(origin)
    clone = tmp_path / "clone"
    _run(["git", "clone", "-q", str(origin), str(clone)], tmp_path)
    _write_diff_artifact(clone)

    (origin / "data" / "last-known-csv-sha.txt").write_text("updated-by-poller\n")
    _run(["git", "add", "-A"], origin)
    _run(["git", "commit", "-q", "-m", "poll update"], origin)
    _run(["git", "fetch", "-q", "origin"], clone)

    monkeypatch.chdir(clone)
    monkeypatch.delenv("PURSUE_REPO_ROOT", raising=False)
    monkeypatch.setattr(paths, "installed_checkout_root", lambda: clone)
    return clone


def test_approve_refuses_when_behind_naming_commit_count(behind_fixture: Path) -> None:
    result = runner.invoke(app, _approve_args(behind_fixture))

    assert result.exit_code != 0, result.output
    assert "1" in result.output
    assert "behind" in result.output
    assert not (behind_fixture / "data" / "tranche-approval-log.jsonl").exists()


def test_approve_refuses_when_behind_only_on_a_tranche_ready_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R7C.31: the poll commits ``data/tranche-ready/<sha12>.json``; a checkout
    missing a newer record is behind the poller even if nothing else moved."""
    origin = tmp_path / "origin"
    _git_init_with_commit(origin)
    clone = tmp_path / "clone"
    _run(["git", "clone", "-q", str(origin), str(clone)], tmp_path)
    _write_diff_artifact(clone)
    record = origin / "data" / "tranche-ready" / f"{_SHA[:12]}.json"
    record.parent.mkdir(parents=True)
    record.write_text("{}\n")
    _run(["git", "add", "-A"], origin)
    _run(["git", "commit", "-q", "-m", "chore(poll): tranche-ready record"], origin)
    _run(["git", "fetch", "-q", "origin"], clone)
    monkeypatch.chdir(clone)
    monkeypatch.delenv("PURSUE_REPO_ROOT", raising=False)
    monkeypatch.setattr(paths, "installed_checkout_root", lambda: clone)

    result = runner.invoke(app, _approve_args(clone))

    assert result.exit_code == 4, result.output
    assert "behind" in result.output and "data/tranche-ready/" in result.output
    assert not (clone / "data" / "tranche-approval-log.jsonl").exists()


def test_approve_allow_behind_with_reason_proceeds_and_writes_audit_row(
    behind_fixture: Path,
) -> None:
    result = runner.invoke(
        app,
        _approve_args(
            behind_fixture, extra=["--allow-behind", "--behind-reason", "verified by hand twice"]
        ),
    )

    assert result.exit_code == 0, result.output
    approval_log = behind_fixture / "data" / "tranche-approval-log.jsonl"
    assert approval_log.exists()

    audit_log = behind_fixture / "data" / "poll-behind-audit-log.jsonl"
    rows = [json.loads(line) for line in audit_log.read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]["commit_count"] == 1
    assert rows[0]["reason"] == "verified by hand twice"
    assert rows[0]["user"] == getpass.getuser()
    assert rows[0]["tranche_sha256"] == _SHA
    assert rows[0]["at"]


def test_approve_allow_behind_without_reason_is_rejected(behind_fixture: Path) -> None:
    result = runner.invoke(app, _approve_args(behind_fixture, extra=["--allow-behind"],
                                              reason=False))

    assert result.exit_code != 0, result.output
    # With both overrides set, split_override_reasons checks each in turn and
    # refuses the first, --allow-behind, naming the flag that takes its reason.
    assert "--skip-audit-reason must be at least" not in result.output
    assert "--behind-reason must be at least" in result.output
    assert "--reason must be at least" not in result.output
    assert not (behind_fixture / "data" / "tranche-approval-log.jsonl").exists()


def test_approve_proceeds_normally_when_caught_up(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    origin = tmp_path / "origin"
    _git_init_with_commit(origin)
    clone = tmp_path / "clone"
    _run(["git", "clone", "-q", str(origin), str(clone)], tmp_path)
    _write_diff_artifact(clone)
    monkeypatch.chdir(clone)
    monkeypatch.delenv("PURSUE_REPO_ROOT", raising=False)
    monkeypatch.setattr(paths, "installed_checkout_root", lambda: clone)

    result = runner.invoke(app, _approve_args(clone))

    assert result.exit_code == 0, result.output
    assert (clone / "data" / "tranche-approval-log.jsonl").exists()


def test_approve_allow_behind_with_a_short_reason_is_rejected(behind_fixture: Path) -> None:
    result = runner.invoke(
        app, _approve_args(behind_fixture, extra=["--allow-behind", "--behind-reason", "  ok  "])
    )

    assert result.exit_code == 2, result.output
    assert "at least 12" in result.output
    assert not (behind_fixture / "data" / "tranche-approval-log.jsonl").exists()
    assert not (behind_fixture / "data" / "poll-behind-audit-log.jsonl").exists()


def test_approve_refuses_when_the_freshness_check_cannot_run(
    behind_fixture: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pursue_index import safe_git

    def _boom(*a: object, **k: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(safe_git.subprocess, "run", _boom)

    result = runner.invoke(app, _approve_args(behind_fixture))

    assert result.exit_code == 4, result.output
    assert "could not verify poll freshness" in result.output
    assert not (behind_fixture / "data" / "tranche-approval-log.jsonl").exists()


# --- one reason per override ------------------------------------------------

def _audit_rows(repo_root: Path) -> list[dict]:
    path = repo_root / "data" / "poll-behind-audit-log.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def _approval_rows(repo_root: Path) -> list[dict]:
    path = repo_root / "data" / "tranche-approval-log.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_each_override_records_its_own_reason(behind_fixture: Path) -> None:
    args = _approve_args(
        behind_fixture, reason=False,
        extra=["--allow-behind", "--behind-reason", "poll commit reviewed by hand",
               "--skip-audit-reason", "upstream host is offline today"],
    )
    result = runner.invoke(app, args)

    assert result.exit_code == 0, result.output
    assert _audit_rows(behind_fixture)[0]["reason"] == "poll commit reviewed by hand"
    audit = json.dumps(_approval_rows(behind_fixture))
    assert "upstream host is offline today" in audit
    assert "poll commit reviewed by hand" not in audit


def test_both_overrides_refuse_the_shared_reason(behind_fixture: Path) -> None:
    args = _approve_args(behind_fixture, reason=False,
                         extra=["--allow-behind", "--reason", "one reason for both flags"])
    result = runner.invoke(app, args)

    assert result.exit_code == 2, result.output
    assert "--behind-reason" in result.output or "--skip-audit-reason" in result.output
    assert not (behind_fixture / "data" / "tranche-approval-log.jsonl").exists()
    assert not (behind_fixture / "data" / "poll-behind-audit-log.jsonl").exists()


def test_both_overrides_refuse_when_one_reason_is_missing(behind_fixture: Path) -> None:
    args = _approve_args(behind_fixture, reason=False,
                         extra=["--allow-behind", "--behind-reason", "poll commit reviewed by hand"])
    result = runner.invoke(app, args)

    assert result.exit_code == 2, result.output
    assert "--skip-audit-reason" in result.output
    assert not (behind_fixture / "data" / "tranche-approval-log.jsonl").exists()


def test_both_overrides_refuse_a_short_own_reason(behind_fixture: Path) -> None:
    args = _approve_args(
        behind_fixture, reason=False,
        extra=["--allow-behind", "--behind-reason", "poll commit reviewed by hand",
               "--skip-audit-reason", "  ok  "])
    result = runner.invoke(app, args)

    assert result.exit_code == 2, result.output
    assert "at least 12" in result.output


def test_single_override_still_accepts_the_shared_reason(behind_fixture: Path) -> None:
    args = _approve_args(behind_fixture, reason=False,
                         extra=["--allow-behind", "--reason", "verified by hand twice"])
    # --skip-audit is still part of the base args; drop it by approving without it
    args = [a for a in args if a != "--skip-audit"]
    result = runner.invoke(app, args)
    # The audit then needs a snapshot the fixture lacks; the behind override itself passed.
    assert _audit_rows(behind_fixture)[0]["reason"] == "verified by hand twice"
    assert result.exit_code == 3, result.output


def test_run_allow_behind_takes_its_own_reason(behind_fixture: Path) -> None:
    result = runner.invoke(app, [
        "ingest", "run", "--tranche", _SHA, "--dry-run", "--allow-behind",
        "--behind-reason", "poll commit reviewed by hand",
        "--log", str(behind_fixture / "data" / "tranche-approval-log.jsonl"),
        "--diff-dir", str(behind_fixture / "data" / "tranche-diffs"),
        "--snapshots-dir", str(behind_fixture / "data" / "manifests" / "snapshots"),
    ])
    assert "no such option" not in result.output.lower(), result.output
    assert _audit_rows(behind_fixture)[0]["reason"] == "poll commit reviewed by hand"
