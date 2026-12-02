"""The suite guard: changes to the suite's own workflow or classifier need a label.

The guard script decides from the changed-file list, the PR labels and who applied the label.
The workflow file is checked structurally: it runs from the base branch and
never checks out or executes pull-request code.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "suite_guard.py"
WORKFLOW = ROOT / ".github" / "workflows" / "suite-guard.yml"
LABEL = "suite-change-approved"


REPO = "owner/repo"
PR = "7"
EVENTS = f"repos/{REPO}/issues/{PR}/events"
ADMIN = "maintainer"


def _labeled(login: str, kind: str = "User", event: str = "labeled", name: str = LABEL) -> dict:
    return {"event": event, "label": name, "login": login, "type": kind}


def _perm(login: str) -> str:
    return f"repos/{REPO}/collaborators/{login}/permission"


_DEFAULT = object()


def _gh_map(events: list[dict] | None, permissions: dict[str, str]) -> dict:
    """Canned ``gh api`` answers by path; a missing path makes the fake gh fail."""
    out: dict = {}
    if events is not None:
        out[EVENTS] = "".join(json.dumps(e) + "\n" for e in events)
    for login, level in permissions.items():
        out[_perm(login)] = level + "\n"
    return out


FAKE_GH = '''import json, os, sys
answers = json.load(open(os.environ["FAKE_GH_ANSWERS"]))
path = next(a for a in sys.argv[1:] if a.startswith("repos/"))
if path not in answers:
    sys.exit(1)
sys.stdout.write(answers[path])
'''


def _run(files: list[str], labels: list[str], events: object = _DEFAULT,
         permissions: object = _DEFAULT) -> subprocess.CompletedProcess:
    """Run the guard: changed files in a list file, labels comma-joined, gh faked.

    ``events=None`` or ``permissions={}`` makes that lookup fail in the fake gh.
    """
    if events is _DEFAULT:
        events = [_labeled(ADMIN)]
    if permissions is _DEFAULT:
        permissions = {ADMIN: "admin"}
    with tempfile.TemporaryDirectory() as d:
        listing = Path(d) / "changed.txt"
        listing.write_text("".join(f + "\n" for f in files))
        answers = Path(d) / "answers.json"
        answers.write_text(json.dumps(_gh_map(events, permissions)))
        gh = Path(d) / "gh"
        gh.write_text(f"#!{sys.executable}\n" + FAKE_GH)
        gh.chmod(0o755)
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--changed-files", str(listing), "--labels", ",".join(labels),
             "--repo", REPO, "--pr", PR, "--gh", str(gh)],
            capture_output=True, text=True, env={**os.environ, "FAKE_GH_ANSWERS": str(answers)},
        )


@pytest.mark.parametrize("path", [
    ".github/workflows/tests.yml", "scripts/ci_code_paths_changed.py",
])
def test_a_protected_change_without_the_label_fails(path: str) -> None:
    assert _run(["src/pursue_index/x.py", path], []).returncode != 0


def test_other_labels_do_not_satisfy_the_guard() -> None:
    assert _run([".github/workflows/tests.yml"], ["documentation"]).returncode != 0


@pytest.mark.parametrize("path", [
    ".github/workflows/tests.yml", "scripts/ci_code_paths_changed.py",
])
def test_a_protected_change_with_the_label_from_an_admin_passes(path: str) -> None:
    assert _run([path], ["x", LABEL]).returncode == 0


def test_an_unrelated_change_passes() -> None:
    assert _run(["src/pursue_index/x.py", "data/a.json", ".github/workflows/other.yml"], []).returncode == 0


def test_similar_names_are_not_protected() -> None:
    assert _run([".github/workflows/tests.yml.bak", "scripts/ci_code_paths_changed.pyc"], []).returncode == 0


def test_an_empty_change_set_passes() -> None:
    assert _run([], []).returncode == 0


@pytest.mark.parametrize("name", ["-h", "--help", "--labels", "--version"])
def test_a_file_name_that_looks_like_an_option_is_read_as_a_file(name: str) -> None:
    assert _run([name, ".github/workflows/tests.yml"], []).returncode == 1


@pytest.mark.parametrize("path", [".github/workflows/suite-guard.yml", "scripts/suite_guard.py"])
def test_the_guard_s_own_files_are_protected(path: str) -> None:
    assert _run([path], []).returncode == 1
    assert _run([path], [LABEL]).returncode == 0


def test_a_missing_change_list_fails() -> None:
    res = subprocess.run([sys.executable, str(SCRIPT), "--changed-files", "/nonexistent/changed.txt", "--labels", "",
                          "--repo", REPO, "--pr", PR], capture_output=True, text=True)
    assert res.returncode != 0


# --- who applied the label ----------------------------------------------------

TESTS_YML = [".github/workflows/tests.yml"]


@pytest.mark.parametrize("login,kind", [
    ("some-app[bot]", "Bot"), ("some-app[bot]", "User"), ("plain-login", "Bot"),
])
def test_a_label_applied_by_an_app_or_bot_is_refused(login: str, kind: str) -> None:
    res = _run(TESTS_YML, [LABEL], [_labeled(login, kind)], {login: "admin"})
    assert res.returncode == 1


def test_a_label_applied_by_an_admin_user_is_accepted() -> None:
    assert _run(TESTS_YML, [LABEL], [_labeled(ADMIN)], {ADMIN: "admin"}).returncode == 0


@pytest.mark.parametrize("level", ["write", "maintain", "read", "none"])
def test_a_label_applied_by_a_user_without_admin_is_refused(level: str) -> None:
    assert _run(TESTS_YML, [LABEL], [_labeled("contributor")], {"contributor": level}).returncode == 1


def test_the_label_present_with_no_matching_event_is_refused() -> None:
    other = _labeled(ADMIN, name="documentation")
    assert _run(TESTS_YML, [LABEL], [other], {ADMIN: "admin"}).returncode == 1


def test_unreadable_events_are_refused() -> None:
    assert _run(TESTS_YML, [LABEL], None, {ADMIN: "admin"}).returncode == 1


def test_an_unreadable_permission_is_refused() -> None:
    assert _run(TESTS_YML, [LABEL], [_labeled(ADMIN)], {}).returncode == 1


def test_the_latest_application_decides() -> None:
    # An admin applied it, it was removed, then an App re-applied it.
    events = [_labeled(ADMIN), _labeled(ADMIN, event="unlabeled"), _labeled("some-app[bot]", "Bot")]
    assert _run(TESTS_YML, [LABEL], events, {ADMIN: "admin", "some-app[bot]": "admin"}).returncode == 1


def test_a_later_admin_application_counts() -> None:
    events = [_labeled("some-app[bot]", "Bot"), _labeled("some-app[bot]", "Bot", event="unlabeled"), _labeled(ADMIN)]
    assert _run(TESTS_YML, [LABEL], events, {ADMIN: "admin"}).returncode == 0


# --- structural checks on the workflow file ---------------------------------

def _wf() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def _steps() -> list[dict]:
    return [s for job in _wf()["jobs"].values() for s in job["steps"]]


def test_the_trigger_is_pull_request_target() -> None:
    wf = _wf()
    triggers = wf.get("on", wf.get(True))
    assert list(triggers) == ["pull_request_target"]


def test_no_step_checks_out_the_pull_request_head() -> None:
    text = WORKFLOW.read_text()
    assert "pull_request.head" not in text
    for step in _steps():
        if str(step.get("uses", "")).startswith("actions/checkout"):
            ref = str(step.get("with", {}).get("ref", ""))
            assert "head" not in ref


def test_every_action_is_pinned_to_a_full_sha() -> None:
    uses = [s["uses"] for s in _steps() if "uses" in s]
    assert uses
    for u in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u), u


def test_permissions_are_read_only() -> None:
    wf = _wf()
    scopes = [wf.get("permissions", {})]
    scopes += [j.get("permissions", {}) for j in wf["jobs"].values()]
    assert scopes[0], "top-level permissions must be declared"
    for perms in scopes:
        assert isinstance(perms, dict)
        for scope, level in perms.items():
            assert level == "read", (scope, level)


def test_no_secrets_are_referenced() -> None:
    assert "secrets." not in WORKFLOW.read_text()
