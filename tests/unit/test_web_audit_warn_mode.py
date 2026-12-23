"""GR3.7: the audit blocks only on a manifest or lockfile change; else it warns.

Runs the workflow's own "changes" step in a throwaway git repository, then
checks the shape of the warn path and of the tracking-issue job.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from tests.support.web_audit_support import ROOT, WORKFLOW, _wf

CLASSIFIER = "scripts/web_audit_paths_changed.py"
NEW = (ROOT / CLASSIFIER).read_text(encoding="utf-8")


def _git(cwd: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }  # fmt: skip
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True
    ).stdout.strip()


def _write(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text, encoding="utf-8")


def _changes(event: str, classifier: str | None, head_paths: list[str]) -> dict:
    step = next(s for s in _wf()["jobs"]["audit"]["steps"] if s.get("id") == "changes")
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        (Path(tmp) / "rt").mkdir()
        _git(repo, "init", "-q")
        _write(repo, "README", "x")
        if classifier is not None:
            _write(repo, CLASSIFIER, classifier)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "-m", "base")
        base = _git(repo, "rev-parse", "HEAD")
        for p in head_paths:
            _write(repo, p, "changed")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-q", "--allow-empty", "-m", "head")
        head = _git(repo, "rev-parse", "HEAD")
        out = Path(tmp) / "out"
        out.write_text("")
        env = {
            **os.environ, "EVENT": event, "BASE_SHA": base, "HEAD_SHA": head,
            "RUNNER_TEMP": str(Path(tmp) / "rt"), "GITHUB_OUTPUT": str(out),
        }  # fmt: skip
        r = subprocess.run(
            ["bash", "-e", "-c", step["run"]], cwd=repo, env=env, capture_output=True, text=True
        )
        assert r.returncode == 0, r.stderr
        return dict(line.split("=", 1) for line in out.read_text().splitlines() if "=" in line)


def test_a_data_only_diff_warns():
    out = _changes("pull_request", NEW, ["web/src/data/finds/f1.json"])
    assert (out["audit"], out["mode"]) == ("true", "warn")


@pytest.mark.parametrize("path", ["web/package-lock.json", "worker/package.json"])
def test_a_lockfile_or_manifest_change_blocks(path):
    out = _changes("pull_request", NEW, [path])
    assert (out["audit"], out["mode"]) == ("true", "block")


def test_an_unrelated_diff_skips_the_audit():
    assert _changes("pull_request", NEW, ["docs/a.md"])["audit"] == "false"


def test_scheduled_and_manual_runs_audit_in_block_mode():
    for event in ("schedule", "workflow_dispatch"):
        out = _changes(event, None, [])
        assert (out["audit"], out["mode"]) == ("true", "block")


def test_every_gate_input_read_from_base_is_a_blocking_path():
    """Whatever the "inputs" step reads from the base commit decides the
    audit, so a change to it must never be downgraded to a warning."""
    run = next(s for s in _wf()["jobs"]["audit"]["steps"] if s.get("id") == "inputs")["run"]
    for path in ("scripts/web_audit_gate.py", "web/audit-build-only.json"):
        assert path in run, path
        assert _classify(path) == "block", path


def _classify(path: str) -> str:
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    import web_audit_paths_changed as pc

    return pc.classify(path)


def test_the_tracking_job_runs_after_a_failed_scheduled_gate():
    job = _wf()["jobs"]["track"]
    assert "always()" in job["if"]
    steps = {s.get("id"): s for s in _wf()["jobs"]["audit"]["steps"]}
    assert "always()" in steps["report"]["if"] or "!cancelled()" in steps["report"]["if"]
    assert "!cancelled()" in steps["gate_worker"]["if"]


# --- the first PR meets the OLD base classifier (true/false only) ----------


def test_an_old_base_classifier_saying_true_blocks():
    old = "import sys\nsys.stdin.read()\nprint('true')\n"
    out = _changes("pull_request", old, ["web/src/data/x.json"])
    assert (out["audit"], out["mode"]) == ("true", "block")


def test_an_old_base_classifier_saying_false_skips():
    old = "import sys\nsys.stdin.read()\nprint('false')\n"
    assert _changes("pull_request", old, ["docs/a.md"])["audit"] == "false"


def test_no_base_classifier_blocks():
    out = _changes("pull_request", None, ["docs/a.md"])
    assert (out["audit"], out["mode"]) == ("true", "block")


# --- the gate steps and the tracking job ------------------------------------


def _steps() -> dict:
    return {s.get("name"): s for s in _wf()["jobs"]["audit"]["steps"]}


def test_the_gates_are_non_blocking_only_in_warn_mode():  # PR data-only diffs
    for name in ("Gate", "Gate (Worker, runtime)"):
        cond = _steps()[name]["continue-on-error"]
        assert "steps.changes.outputs.mode == 'warn'" in cond
    assert _steps()["Gate"]["id"] and _steps()["Gate (Worker, runtime)"]["id"]


def test_a_warning_is_reported_and_exposed_to_the_job_outputs():
    job = _wf()["jobs"]["audit"]
    assert "warned" in job["outputs"] and "advisories" in job["outputs"]
    step = next(s for s in job["steps"] if s.get("id") == "report")
    assert "::warning" in step["run"]
    assert "outcome == 'failure'" in step["if"]


def test_the_audit_job_stays_read_only_and_secretless():
    job = _wf()["jobs"]["audit"]
    assert "secrets." not in str(job)
    assert _wf()["permissions"] == {"contents": "read"}


def _track() -> dict:
    return _wf()["jobs"]["track"]


def test_the_tracking_job_runs_only_for_a_warning_off_a_pull_request():
    job = _track()
    assert job["needs"] == "audit"
    assert "needs.audit.outputs.warned == 'true'" in job["if"]
    assert "github.event_name != 'pull_request'" in job["if"]


def test_the_tracking_job_skips_with_a_warning_when_the_secret_is_absent():
    step = next(s for s in _track()["steps"] if "run" in s and "tracking_issue" in s["run"])
    assert "WEB_AUDIT_ISSUE_TOKEN" in step["env"]["GH_TOKEN"]
    assert "::warning" in step["run"] and "WEB_AUDIT_ISSUE_TOKEN" in step["run"]
    assert r"\|" not in step["run"]
    assert "exit 0" in step["run"]


def test_the_public_workflow_names_no_private_repo():
    text = WORKFLOW.read_text(encoding="utf-8").lower()
    assert "ops" + "ec" not in text  # the private repo's name stays out of the file


def _tracking_step() -> dict:
    return next(s for s in _track()["steps"] if "run" in s and "tracking_issue" in s["run"])


def test_the_target_repo_comes_from_a_variable_through_env():
    step = _tracking_step()
    assert "vars.WEB_AUDIT_ISSUE_REPO" in step["env"]["ISSUE_REPO"]
    assert "github.repository" in step["env"]["CURRENT_REPO"]
    assert "${{" not in step["run"]
    assert "needs.audit.outputs.advisories" in step["env"]["ADVISORIES"]


def _run_tracking(env_extra: dict) -> subprocess.CompletedProcess:
    run = _tracking_step()["run"].replace(
        "python3 -I scripts/web_audit_tracking_issue.py", "echo FILED"
    )
    env = {"PATH": os.environ["PATH"], **env_extra}
    return subprocess.run(["bash", "-e", "-c", run], env=env, capture_output=True, text=True)


@pytest.mark.parametrize(
    ("env", "named"),
    [
        ({"GH_TOKEN": "t"}, "WEB_AUDIT_ISSUE_REPO"),
        ({"ISSUE_REPO": "o/n"}, "WEB_AUDIT_ISSUE_TOKEN"),
        ({}, "WEB_AUDIT_ISSUE_REPO"),
    ],
)
def test_a_missing_variable_or_secret_warns_and_exits_zero(env, named):
    r = _run_tracking(env)
    assert r.returncode == 0
    assert r.stdout.count("::warning") == 1 and named in r.stdout
    assert "FILED" not in r.stdout


def test_both_set_runs_the_script():
    r = _run_tracking({"GH_TOKEN": "t", "ISSUE_REPO": "o/n"})
    assert r.returncode == 0 and "FILED" in r.stdout and "::warning" not in r.stdout
