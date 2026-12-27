"""The poll lane's R2 archive is retried until every tranche PDF/IMG card has a row.

The first-tick archive (``r2_archive``) used to be one-shot and exited 0 without
credentials, so tranche d003b03368b9 got no registry rows and nothing retried.
Pins on ``.github/workflows/poll-pursue.yml``:

* both archive invocations fail on missing credentials and are paced;
* every tick that did not run the first-tick archive lists the tranche cards
  still lacking a row (``r2_archive_backlog.py``) and, when there are any,
  archives exactly that worklist;
* the retried rows land on the rolling ``verify/registry`` branch (never main),
  and every retry step's failure turns the run red.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "poll-pursue.yml"


def _steps() -> list[dict]:
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["poll"]["steps"]


def _by_id(step_id: str) -> dict:
    return next(s for s in _steps() if s.get("id") == step_id)


def _index(step_id: str) -> int:
    return next(i for i, s in enumerate(_steps()) if s.get("id") == step_id)


def test_both_archive_runs_require_credentials_and_are_paced() -> None:
    for step_id in ("r2_archive", "r2_retry"):
        run = _by_id(step_id)["run"]
        assert "--require-credentials" in run, step_id
        assert re.search(r"--pace-seconds \d", run), step_id
        assert "--asset-types PDF,IMG" in run, step_id


def test_the_backlog_is_checked_on_every_tick_the_first_archive_did_not_run() -> None:
    cond = str(_by_id("retry_wt")["if"])
    assert "steps.r2_archive.outcome == 'skipped'" in cond
    assert "steps.poll.outcome == 'success'" in cond
    assert "changed" not in cond  # an unchanged tick retries too
    backlog = _by_id("r2_backlog")
    assert "steps.retry_wt.outcome == 'success'" in str(backlog["if"])
    run = backlog["run"]
    assert "scripts/r2_archive_backlog.py" in run and "$GITHUB_OUTPUT" in run
    # rows on main and rows still awaiting merge on the branch both count as present
    assert run.count("--registry") == 2 and '"$WT/data/asset-bytes-registry.jsonl"' in run


def test_the_retry_archives_exactly_the_backlog_worklist_on_the_branch_registry() -> None:
    retry = _by_id("r2_retry")
    cond = str(retry["if"])
    assert "steps.r2_backlog.outcome == 'success'" in cond
    assert "steps.r2_backlog.outputs.count != '0'" in cond
    env = retry["env"]
    assert env["WORKLIST"] == "${{ steps.r2_backlog.outputs.worklist }}"
    assert env["MANIFEST"] == "${{ steps.r2_backlog.outputs.manifest }}"
    run = retry["run"]
    for flag in ('--worklist "$WORKLIST"', '--manifest "$MANIFEST"',
                 '--registry "$WT/data/asset-bytes-registry.jsonl"'):
        assert flag in run
    assert retry.get("continue-on-error") is True  # the commit still lands partial rows


def test_retried_rows_are_committed_to_verify_registry_only() -> None:
    commit = _by_id("retry_commit")
    cond = str(commit["if"])
    assert "steps.r2_retry.outcome == 'success'" in cond
    assert "steps.r2_retry.outcome == 'failure'" in cond
    assert commit["env"]["VERIFY_BRANCH"] == "verify/registry"
    run = commit["run"]
    assert 'refs/heads/${VERIFY_BRANCH}"' in run
    assert '--registry "$WT/data/asset-bytes-registry.jsonl"' in run  # root refreshed there
    pr = _by_id("retry_pr")
    assert "steps.retry_commit.outputs.appended == 'true'" in str(pr["if"])
    assert pr["env"]["VERIFY_BRANCH"] == "verify/registry"


def test_retry_steps_run_after_the_first_archive_commit_and_before_the_reraise() -> None:
    propagate = next(i for i, s in enumerate(_steps()) if s.get("name") == "Propagate failure exit code")
    order = [_index(i) for i in ("registry_commit", "retry_wt", "r2_backlog", "r2_retry",
                                 "retry_commit", "retry_pr")]
    assert order == sorted(order) and order[-1] < propagate
    cond = str(_steps()[propagate]["if"])
    for step_id in ("retry_wt", "r2_backlog", "r2_retry", "retry_commit", "retry_pr"):
        assert f"steps.{step_id}.outcome == 'failure'" in cond, step_id


def test_no_comment_still_promises_a_clean_exit_without_credentials() -> None:
    text = WORKFLOW.read_text()
    assert "exits 0 cleanly" not in text
    assert "warn and skip here (exit 0)" not in text


def test_the_retry_failure_ledger_is_wired_listing_record_and_commit() -> None:
    assert '--ledger "$WT/data/r2-archive-retry-failures.json"' in _by_id("r2_backlog")["run"]
    rec = _index("r2_record")
    assert _index("r2_retry") < rec < _index("retry_commit")
    cond = str(_steps()[rec]["if"])
    assert "steps.r2_retry.outcome == 'success'" in cond and "steps.r2_retry.outcome == 'failure'" in cond
    assert "r2-archive-retry-failures.json" in _by_id("retry_commit")["run"]


def test_the_retry_and_record_steps_share_the_failed_list_path() -> None:
    path = '"$RUNNER_TEMP/r2-retry-failed.json"'
    assert f"--failed-out {path}" in _by_id("r2_retry")["run"]
    assert f"--failed-in {path}" in _by_id("r2_record")["run"]


def test_the_propagate_step_names_the_record_step() -> None:
    step = next(s for s in _steps() if s.get("name") == "Propagate failure exit code")
    assert "steps.r2_record.outcome == 'failure'" in str(step["if"])


def test_the_retry_pr_body_and_commit_message_mention_the_ledger() -> None:
    run = _by_id("retry_pr")["run"]
    assert "retry-failure ledger" in run and "deleting a ledger entry re-enables" in run
    assert "retry ledger updated" in _by_id("retry_commit")["run"]


def test_the_retry_worktree_is_built_from_the_checked_out_sha_not_head() -> None:
    step = _by_id("retry_wt")
    base = step["env"]["BASE_SHA"]
    assert base == "${{ github.sha }}"
    assert "${{" not in step["run"]  # never interpolated into the script
    assert 'worktree add --detach "$wt" "$BASE_SHA"' in step["run"]
    assert 'worktree add --detach "$wt" HEAD' not in step["run"]


def test_the_retry_install_hiccup_does_not_end_the_job_and_gates_the_retry() -> None:
    install = next(s for s in _steps() if s.get("name") == "Install archive deps for the retry")
    assert install.get("continue-on-error") is True
    assert install.get("id")
    retry_cond = str(_by_id("r2_retry")["if"])
    assert f"steps.{install['id']}.outcome == 'success'" in retry_cond
    propagate = next(s for s in _steps() if s.get("name") == "Propagate failure exit code")
    assert f"steps.{install['id']}.outcome == 'failure'" in str(propagate["if"])


def test_the_poll_retry_passes_the_pace_explicitly() -> None:
    assert "--pace-seconds 1" in _by_id("r2_retry")["run"]


def test_the_comments_do_not_claim_new_tranche_cards_archive_on_the_first_tick() -> None:
    text = WORKFLOW.read_text()
    assert "every card of its manifest" not in text
    assert "not in latest.json on main" in text
    assert "daily probation warning after 3 charges" in text
    assert "malformed ledger" in text


def _run_retry_commit(tmp_path: Path, *, rows: bool) -> str:
    import os
    import shutil
    import subprocess

    def git(*args: str, cwd: Path = tmp_path / "main") -> str:
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    (tmp_path / "main").mkdir()
    subprocess.run(["git", "init", "-q", "--bare", str(tmp_path / "origin.git")], check=True)
    git("init", "-q", "-b", "main")
    git("config", "user.name", "t")
    git("config", "user.email", "t@example.com")
    (tmp_path / "main" / "scripts").mkdir()
    repo = WORKFLOW.parents[2]
    # registry_root.py and its local-import closure: the shared line splitter,
    # which loads the stdlib-only registry leaf from src/ by file path.
    for rel in ("scripts/registry_root.py", "scripts/_registry_lines.py",
                "src/pursue_index/release/bytes_registry.py"):
        (tmp_path / "main" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(repo / rel, tmp_path / "main" / rel)
    (tmp_path / "main" / "README").write_text("x")
    git("add", "-A")
    git("commit", "-qm", "base")
    git("remote", "add", "origin", str(tmp_path / "origin.git"))
    wt = tmp_path / "wt"
    git("worktree", "add", "-q", "--detach", str(wt))
    (wt / "data").mkdir()
    (wt / "data" / "r2-archive-retry-failures.json").write_text('{"abc": 1}')
    if rows:
        row = '{"card_id":"a","byte_sha":"' + "0" * 64 + '"}\n'
        (wt / "data" / "asset-bytes-registry.jsonl").write_text(row)
    out = tmp_path / "gh_output"
    out.touch()
    env = {**os.environ, "WT": str(wt), "VERIFY_BRANCH": "verify/registry", "GITHUB_OUTPUT": str(out)}
    subprocess.run(["bash", "-e", "-c", _by_id("retry_commit")["run"]], cwd=tmp_path / "main",
                   env=env, check=True, capture_output=True, text=True)
    pushed = subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/heads/verify/registry"],
                            cwd=tmp_path / "origin.git", capture_output=True, text=True)
    assert pushed.returncode == 0, "the ledger change is still committed and pushed"
    return out.read_text()


def test_a_ledger_only_change_commits_but_does_not_open_or_bump_the_pr(tmp_path: Path) -> None:
    out = _run_retry_commit(tmp_path, rows=False)
    assert "appended=true" not in out
    assert "steps.retry_commit.outputs.appended == 'true'" in str(_by_id("retry_pr")["if"])


def test_a_run_with_registry_rows_still_opens_the_pr(tmp_path: Path) -> None:
    out = _run_retry_commit(tmp_path, rows=True)
    assert "appended=true" in out
