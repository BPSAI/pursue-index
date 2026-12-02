"""The suite guard: changes to the suite's own workflow or classifier need a label.

The guard script decides from the changed-file list and the PR labels alone.
The workflow file is checked structurally: it runs from the base branch and
never checks out or executes pull-request code.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "suite_guard.py"
WORKFLOW = ROOT / ".github" / "workflows" / "suite-guard.yml"
LABEL = "suite-change-approved"


def _run(files: list[str], labels: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *files, "--labels", *labels],
        capture_output=True, text=True,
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
def test_a_protected_change_with_the_label_passes(path: str) -> None:
    assert _run([path], ["x", LABEL]).returncode == 0


def test_an_unrelated_change_passes() -> None:
    assert _run(["src/pursue_index/x.py", "data/a.json", ".github/workflows/other.yml"], []).returncode == 0


def test_similar_names_are_not_protected() -> None:
    assert _run([".github/workflows/tests.yml.bak", "scripts/ci_code_paths_changed.pyc"], []).returncode == 0


def test_an_empty_change_set_passes() -> None:
    assert _run([], []).returncode == 0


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
