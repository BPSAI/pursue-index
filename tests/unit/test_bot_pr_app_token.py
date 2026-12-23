"""CLS2.2: the three rolling bot-PR workflows push + open/update their PR
with a narrowed GitHub App token, not ``GITHUB_TOKEN``.

Events caused by ``GITHUB_TOKEN`` don't start workflows, so the required
check never ran on ``verify/registry`` or ``wayback/history`` PRs and they
couldn't land. Each of ``verify-assets-daily.yml``, ``verify-assets-weekly.yml``
and ``wayback-after-deploy.yml`` now mints a narrowed App token right before
the step that first pushes its rolling bot branch, and uses that token for
exactly two things: the one push command (scoped to that command only, never
written to git config) and ``GH_TOKEN`` on the step that lists/creates/edits
the rolling PR. Every other step -- including every issue-opening step, the
checkout ``token:`` input and the job-level ``permissions:`` block -- is
untouched and keeps ``GITHUB_TOKEN``.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"

ACTION_REF = "actions/create-github-app-token@acaece7d8da19e4b5d04e168913c70a76932682e"

# (workflow file, job id, push step id, pr step id or None when unidentified)
WORKFLOWS = [
    ("verify-assets-daily.yml", "verify", "registry_commit", "verify_pr"),
    ("verify-assets-weekly.yml", "full-hash", "registry_commit", "verify_pr"),
    ("wayback-after-deploy.yml", "wayback-save", "commit", None),
]


@lru_cache
def _load(name: str) -> dict:
    """Cached so repeated calls return the SAME dict objects -- callers rely
    on step-object identity (``is`` / ``index``) to locate steps by position."""
    return yaml.safe_load((WORKFLOWS_DIR / name).read_text())


def _steps(name: str, job_id: str) -> list[dict]:
    return _load(name)["jobs"][job_id]["steps"]


def _step_by_id(name: str, job_id: str, step_id: str) -> dict:
    for step in _steps(name, job_id):
        if step.get("id") == step_id:
            return step
    raise AssertionError(f"{name}: no step with id {step_id!r}")


def _app_token_step(name: str, job_id: str) -> dict:
    return _step_by_id(name, job_id, "app-token")


def _pr_step(name: str, job_id: str, push_step_id: str, pr_step_id: str | None) -> dict:
    """The step that lists/creates/edits the rolling PR.

    For wayback-after-deploy.yml, that step has no ``id:`` -- matched by its
    stable name prefix instead (and excluded from the app-token/push steps,
    whose own names also happen to contain the substring "PR").
    """
    if pr_step_id is not None:
        return _step_by_id(name, job_id, pr_step_id)
    push_step = _step_by_id(name, job_id, push_step_id)
    for step in _steps(name, job_id):
        if step is push_step or step.get("id") == "app-token":
            continue
        if (step.get("name") or "").startswith("Keep one open"):
            return step
    raise AssertionError(f"{name}: no PR step found")


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_workflow_yaml_parses(name, job_id, push_id, pr_id) -> None:
    _load(name)


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_exactly_one_app_token_step_with_pinned_sha_and_version_comment(
    name, job_id, push_id, pr_id
) -> None:
    text = (WORKFLOWS_DIR / name).read_text()
    assert text.count(f"uses: {ACTION_REF}") == 1, name
    assert re.search(rf"uses: {re.escape(ACTION_REF)}\s*#\s*v3\.5\.0\s*\n", text), (
        f"{name}: expected `# v3.5.0` comment directly after the pinned uses: line"
    )
    app_token_steps = [s for s in _steps(name, job_id) if s.get("id") == "app-token"]
    assert len(app_token_steps) == 1, name
    assert app_token_steps[0]["uses"] == ACTION_REF, name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_app_token_with_block_has_exactly_the_required_keys(name, job_id, push_id, pr_id) -> None:
    step = _app_token_step(name, job_id)
    assert step["with"] == {
        "app-id": "${{ secrets.CI_APP_ID }}",
        "private-key": "${{ secrets.CI_APP_PRIVATE_KEY }}",
        "repositories": "pursue-index",
        "permission-contents": "write",
        "permission-pull-requests": "write",
    }, name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_app_token_step_shares_the_push_steps_if_condition_and_runs_first(
    name, job_id, push_id, pr_id
) -> None:
    steps = _steps(name, job_id)
    app_token = _app_token_step(name, job_id)
    push_step = _step_by_id(name, job_id, push_id)
    assert app_token.get("if") == push_step.get("if"), name
    app_token_idx = next(i for i, s in enumerate(steps) if s is app_token)
    push_idx = next(i for i, s in enumerate(steps) if s is push_step)
    assert app_token_idx < push_idx, name
    # Directly before: nothing else sits between the mint and the push.
    assert push_idx - app_token_idx == 1, name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_token_output_used_in_exactly_two_steps(name, job_id, push_id, pr_id) -> None:
    token_expr = "steps.app-token.outputs.token"
    push_step = _step_by_id(name, job_id, push_id)
    pr_step = _pr_step(name, job_id, push_id, pr_id)
    users = [
        step
        for step in _steps(name, job_id)
        if token_expr in (str(step.get("env") or {}) + str(step.get("run") or ""))
    ]
    assert len(users) == 2, f"{name}: {token_expr} used in {len(users)} step(s), want 2: {users}"
    assert any(u is push_step for u in users), name
    assert any(u is pr_step for u in users), name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_pr_step_gh_token_is_the_app_token_and_issue_steps_keep_github_token(
    name, job_id, push_id, pr_id
) -> None:
    pr_step = _pr_step(name, job_id, push_id, pr_id)
    assert pr_step["env"]["GH_TOKEN"] == "${{ steps.app-token.outputs.token }}", name
    for step in _steps(name, job_id):
        if step is pr_step or step.get("id") == "app-token":
            continue
        if "issue" in (step.get("name") or "").lower() and "create" in str(step.get("run") or ""):
            env = step.get("env") or {}
            if "GH_TOKEN" in env:
                assert env["GH_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}", (name, step.get("name"))


# The one legitimate reference to the raw App token: computing the base64
# basic-auth value inside the push step's own shell.
_BASIC_ASSIGNMENT = re.compile(
    r'^\s*basic=\$\(printf \'x-access-token:%s\' "\$APP_TOKEN" \| base64 -w0\)\s*$'
)


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_push_command_uses_app_token_for_that_command_only(name, job_id, push_id, pr_id) -> None:
    step = _step_by_id(name, job_id, push_id)
    run = step["run"]
    assert "APP_TOKEN" in (step.get("env") or {}), name
    assert step["env"]["APP_TOKEN"] == "${{ steps.app-token.outputs.token }}", name

    lines = run.splitlines()
    basic_lines = [ln for ln in lines if _BASIC_ASSIGNMENT.match(ln)]
    assert len(basic_lines) == 1, f"{name}: expected exactly one base64 basic-auth computation"

    # $APP_TOKEN is only ever read inside that one basic-auth computation.
    other_app_token_lines = [ln for ln in lines if "$APP_TOKEN" in ln and not _BASIC_ASSIGNMENT.match(ln)]
    assert not other_app_token_lines, f"{name}: $APP_TOKEN used outside the base64 computation: {other_app_token_lines}"

    assert "AUTHORIZATION: basic" in run, name
    assert "GIT_CONFIG_KEY_0=http.https://github.com/.extraheader" in run, name
    assert 'GIT_CONFIG_VALUE_0="AUTHORIZATION: basic ${basic}"' in run, name

    # Never a bare `git config` write of the token/header (only the
    # GIT_CONFIG_* env-var scoping above, or a `-c` override, touches no
    # config file) and never a credential-carrying `git remote set-url`.
    for line in lines:
        stripped = line.strip()
        if re.match(r"git(\s+-C\s+\S+)?\s+config\s", stripped) and " -c " not in stripped:
            assert "extraheader" not in stripped.lower() and "AUTHORIZATION" not in stripped, (
                f"{name}: bare `git config` write of the token found: {line!r}"
            )
        assert "remote set-url" not in stripped, f"{name}: git remote set-url found: {line!r}"

    # Nothing writes the token/base64 to a file, GITHUB_ENV or GITHUB_OUTPUT.
    for sink in ("GITHUB_ENV", "GITHUB_OUTPUT"):
        for line in lines:
            if sink in line and ("basic" in line or "APP_TOKEN" in line):
                raise AssertionError(f"{name}: token material written to {sink}: {line!r}")


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_no_step_echoes_or_prints_the_token_anywhere_in_the_job(
    name, job_id, push_id, pr_id
) -> None:
    for step in _steps(name, job_id):
        run = step.get("run") or ""
        for line in run.splitlines():
            if _BASIC_ASSIGNMENT.match(line):
                continue  # the one sanctioned computation, not a print
            if re.search(r"\b(echo|printf|cat)\b", line) and re.search(
                r"\$(APP_TOKEN|basic)\b|\$\{(APP_TOKEN|basic)\}", line
            ):
                raise AssertionError(f"{name}: token material possibly echoed: {line!r}")


# The job-level `permissions:` block and checkout `token:` input the base
# branch (fix/poll-retry-bot-pr-token) shipped for each workflow. Pinned as
# literals rather than diffed against that git ref, so the check doesn't
# depend on the ref being fetchable in a shallow CI checkout.
EXPECTED_PERMISSIONS = {
    "verify-assets-daily.yml": {"contents": "write", "issues": "write", "pull-requests": "write"},
    "verify-assets-weekly.yml": {"contents": "write", "pull-requests": "write"},
    "wayback-after-deploy.yml": {"contents": "write", "pull-requests": "write"},
}
EXPECTED_CHECKOUT_TOKEN = {
    "verify-assets-daily.yml": None,
    "verify-assets-weekly.yml": None,
    "wayback-after-deploy.yml": "${{ secrets.GITHUB_TOKEN }}",
}


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_permissions_and_checkout_token_are_untouched(name, job_id, push_id, pr_id) -> None:
    doc = _load(name)
    assert doc.get("permissions") == EXPECTED_PERMISSIONS[name], name
    for job in doc["jobs"].values():
        assert job.get("permissions") is None, name

    checkout_tokens = [
        (step.get("with") or {}).get("token")
        for job in doc["jobs"].values()
        for step in job.get("steps", [])
        if str(step.get("uses", "")).startswith("actions/checkout@")
    ]
    assert checkout_tokens == [EXPECTED_CHECKOUT_TOKEN[name]], name
