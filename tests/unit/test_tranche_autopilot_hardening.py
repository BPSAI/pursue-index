"""Hardening of ``tranche autopilot``: scope preview, commit scope, redaction,
unexpected errors. Same tmp-checkout + ``FakeRunner`` setup as the engine tests.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from pursue_index.tranche_autopilot import ExitCode
from pursue_index.tranche_autopilot.runner import CommandResult
from tests.support.autopilot_fakes import (
    SHA,
    FakeRunner,
    make_checkout,
    receipt,
    run_engine,
    steps_by_name,
    write_pdf_worklist,
)
from tests.support.autopilot_gate_fakes import as_gate

_run = run_engine
_steps = steps_by_name


def _drift_bytes(repo: Path, data_root: Path, card_id: str = "0123456789abcdef") -> None:
    """A registry byte sha that differs from the card's OCR sidecar."""
    (repo / "data" / "asset-bytes-registry.jsonl").write_text(
        json.dumps({"card_id": card_id, "byte_sha256": "1" * 64,
                    "current_key": f"{card_id}.pdf"}) + "\n")
    meta = data_root / "ocr" / card_id / "meta.json"
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({"pdf_sha256": "2" * 64}))
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "registry"], cwd=repo, check=True)


def test_scope_preview_refuses_before_approval_is_recorded(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    root = tmp_path / "data-root"
    root.mkdir()
    _drift_bytes(repo, root)
    runner = FakeRunner(repo)
    code, doc = _run(tmp_path, repo, runner, data_root=root)
    assert code == ExitCode.NEEDS_LEASE
    assert doc["failed_step"] == "scope-preview"
    assert "1 PDF/IMG" in _steps(doc)["scope-preview"]["detail"]
    assert runner.release_calls() == []


def test_unexpected_error_still_writes_a_result_with_a_documented_code(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)

    def explode(argv, cwd):
        raise RuntimeError("bug")

    runner.gates["storage-verify"] = explode
    code, doc = _run(tmp_path, repo, runner)
    assert code == ExitCode.GATE_FAILED
    assert doc["failed_step"] == "storage-verify"
    assert "internal error" in doc["message"]


def test_non_object_receipt_is_a_missing_precondition(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, None)
    path = repo / "data" / "tranche-diffs" / f"tranche-diff-{SHA[:12]}.json"
    path.write_text("[]")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "r"], cwd=repo, check=True)
    code, doc = _run(tmp_path, repo, FakeRunner(repo))
    assert code == ExitCode.PRECONDITION
    assert "not a JSON object" in doc["message"]


def test_changes_outside_data_and_web_are_not_committed(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)

    def ship_ready(argv, cwd):
        (repo / "stray.log").write_text("x")
        return CommandResult(0)

    runner.gates["ship-ready"] = as_gate(ship_ready)
    code, doc = _run(tmp_path, repo, runner)
    assert code == ExitCode.GATE_FAILED
    assert doc["failed_step"] == "commit"
    assert "stray.log" in _steps(doc)["commit"]["detail"]
    assert doc["promote_commits"] == []


def test_child_output_is_redacted_in_the_result(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    leak = "ANTHROPIC_API_KEY=sk-ant-abcdefghijklmnop failed; token sk-abcdefghijklmnopqr"
    runner.gates["storage-verify"] = lambda a, c: CommandResult(1, "", leak)
    _code, doc = _run(tmp_path, repo, runner)
    detail = _steps(doc)["storage-verify"]["detail"]
    assert "sk-" not in detail
    assert "ANTHROPIC_API_KEY=<redacted>" in detail


def test_new_build_byproducts_are_not_committed(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)

    def web_tests(argv, cwd):  # the web test rows run in the ship-ready call
        (repo / "web" / "coverage").mkdir()
        (repo / "web" / "coverage" / "lcov.info").write_text("x")
        return CommandResult(0)

    runner.gates["ship-ready"] = as_gate(web_tests)
    code, doc = _run(tmp_path, repo, runner)
    assert code == ExitCode.GATE_FAILED
    assert "web/coverage/lcov.info" in _steps(doc)["commit"]["detail"]


def test_new_files_under_site_data_are_committed(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)

    def ship_ready(argv, cwd):
        (repo / "web" / "public" / "data").mkdir(parents=True)
        (repo / "web" / "public" / "data" / "cards.json").write_text("{}")
        return CommandResult(0)

    runner.gates["ship-ready"] = as_gate(ship_ready)
    code, doc = _run(tmp_path, repo, runner)
    assert code == ExitCode.DONE
    assert "web/public/data/cards.json" in doc["changed_paths"]["paths"]


def test_dry_run_refusal_after_this_run_approved_says_so(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)

    def dry_run(argv, cwd):
        write_pdf_worklist(repo, SHA, ["0123456789abcdef"])
        return CommandResult(0)

    runner.dry_run = dry_run
    code, doc = _run(tmp_path, repo, runner)
    assert code == ExitCode.NEEDS_LEASE
    assert "autopilot approval" in doc["message"]


@pytest.mark.parametrize("leak", [
    "Authorization: Bearer abcdef0123456789",
    "id AKIAABCDEFGHIJKLMNOP here",
    "fetch https://user:hunter2pass@example.invalid/x failed",
    '{"api_key": "abcdef0123456789"}',
])
def test_more_credential_shapes_are_redacted(leak: str) -> None:
    from pursue_index.tranche_autopilot.result import redact

    out = redact(leak)
    assert not any(s in out for s in ("abcdef0123456789", "AKIAABCDEFGHIJKLMNOP", "hunter2pass"))


# Built by concatenation so no literal here looks like a live token to a scanner.
_FILLER = "Ab3" * 12


@pytest.mark.parametrize("leak", [
    "remote: https://github.com/x " + "ghp" + "_" + _FILLER,
    "token " + "github" + "_pat_" + _FILLER,
    "voyage " + "pa" + "-" + _FILLER,
    "slack " + "xox" + "b-" + _FILLER,
    "jwt " + "eyJ" + _FILLER + "." + _FILLER + "." + _FILLER,
    "-----BEGIN " + "PRIVATE KEY-----\n" + _FILLER + "\n-----END " + "PRIVATE KEY-----",
    "-----BEGIN RSA " + "PRIVATE KEY-----\n" + _FILLER + " (truncated output)",
    "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----\n" + _FILLER + "\n-----END PGP " + "PRIVATE KEY BLOCK-----",
    "slack " + "xapp" + "-" + _FILLER,
    "slack " + "xox" + "e-" + _FILLER,
    "GH_TOKEN_" + "ghp" + "_" + _FILLER,
    "stripe " + "sk" + "_live_" + _FILLER,
    "google " + "AIza" + _FILLER[:35],
    "posted to https://" + "hooks.slack.com/services/" + _FILLER,
    "unsigned " + "eyJ" + _FILLER + "." + _FILLER + ".",
])
def test_prefixed_tokens_jwts_and_private_keys_are_redacted(leak: str) -> None:
    from pursue_index.tranche_autopilot.result import redact

    assert _FILLER not in redact(leak)


def test_redaction_keeps_the_surrounding_text_and_stops_at_the_pem_end() -> None:
    from pursue_index.tranche_autopilot.result import redact

    pem = "-----BEGIN " + "PRIVATE KEY-----\n" + _FILLER + "\n-----END " + "PRIVATE KEY-----"
    out = redact("before " + "ghp" + "_" + _FILLER + " middle\n" + pem + "\nafter")
    assert out == "before <redacted> middle\n<redacted>\nafter"


def test_hashes_and_ordinary_text_are_not_redacted() -> None:
    from pursue_index.tranche_autopilot.result import redact

    text = "tranche " + "a1" * 32 + " promoted; see pa-ge 3 and eyJ.x"
    assert redact(text) == text


def test_stopped_run_reports_tracked_paths_it_left_modified(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.gates["ship-ready"] = lambda a, c: CommandResult(2, "", "red")
    code, doc = _run(tmp_path, repo, runner)
    assert code == ExitCode.GATE_FAILED
    # dry run rewrote the work-list, promote rewrote the manifest; nothing is undone
    assert doc["left_modified"] == ["data/ingest-worklist.txt", "data/manifests/latest.json"]
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True,
                            text=True, check=True).stdout
    assert "latest.json" in status


def test_refusal_before_any_step_reports_nothing_left_modified(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, None)
    code, doc = _run(tmp_path, repo, FakeRunner(repo))
    assert code == ExitCode.AWAITING_POLL_PR
    assert doc["left_modified"] == []


def test_success_leaves_nothing_modified(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    code, doc = _run(tmp_path, repo, FakeRunner(repo))
    assert code == ExitCode.DONE
    assert doc["left_modified"] == []


@pytest.mark.parametrize("url", ["git@github.com:acme/widgets.git",
                                 "https://github.com/acme/widgets",
                                 "ssh://git@github.com/acme/widgets.git"])
def test_gh_lines_name_the_repo_from_origin(tmp_path: Path, url: str) -> None:
    repo = make_checkout(tmp_path, receipt())
    subprocess.run(["git", "remote", "add", "origin", url], cwd=repo, check=True)
    code, doc = _run(tmp_path, repo, FakeRunner(repo), expected_slug="acme/widgets")
    assert code == ExitCode.DONE
    gh = [line for line in doc["operator_next"] if "gh pr" in line]
    assert len(gh) == 2
    assert all(line.startswith("gh pr") and "--repo acme/widgets " in line for line in gh)


def test_gh_lines_cd_into_the_checkout_without_a_usable_origin(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    subprocess.run(["git", "remote", "add", "origin", "https://example.invalid/a;b/c"],
                   cwd=repo, check=True)
    code, doc = _run(tmp_path, repo, FakeRunner(repo))
    assert code == ExitCode.DONE
    gh = [line for line in doc["operator_next"] if "gh pr" in line]
    assert all(line.startswith(f"cd {repo} && gh pr") and "--repo" not in line for line in gh)


@pytest.mark.parametrize("url,slug", [
    ("git@github.com:acme/widgets.git", "acme/widgets"),
    ("https://github.com/acme/widgets.git/", "acme/widgets"),
    ("https://github.com/acme/wid;gets", None),
    ("https://gitlab.com/acme/widgets", None),
    ("git@github.com:acme/../x", None),
])
def test_repo_slug_is_validated(url: str, slug: str | None) -> None:
    from pursue_index.tranche_autopilot.result import repo_slug

    assert repo_slug(url) == slug


def test_status_keeps_the_source_of_an_unstaged_rename() -> None:
    # Porcelain reports a worktree-only rename as " R"; the
    # source path must still be read (and committed as a deletion), not
    # consumed as the next entry's status line.
    from types import SimpleNamespace

    from pursue_index.tranche_autopilot import gitops

    out = "\0".join([" R new.json", "old.json", "R  a2.json", "a1.json", " M other.json", ""])

    def runner(args, cwd=None, timeout=None, env=None):
        return SimpleNamespace(returncode=0, stdout=out, stderr="")

    rows = gitops._status(runner, Path("."), env={})
    paths = sorted(p for _, p in rows)
    assert paths == ["a1.json", "a2.json", "new.json", "old.json", "other.json"]


def test_a_refused_step_keeps_no_success_exit_code(tmp_path: Path) -> None:
    from pursue_index.tranche_autopilot.result import schema_path
    from pursue_index.tranche_ready.schema import load_schema, validate

    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)

    def dry_run(argv, cwd):
        write_pdf_worklist(repo, SHA, ["0123456789abcdef"])
        return CommandResult(0)  # the command succeeded; the scope is refused

    runner.dry_run = dry_run
    code, doc = _run(tmp_path, repo, runner)
    assert code == ExitCode.NEEDS_LEASE
    step = _steps(doc)["dry-run-scope"]
    assert step["status"] == "failed"
    assert step["exit_code"] is None
    assert validate(doc, load_schema(schema_path())) == []
