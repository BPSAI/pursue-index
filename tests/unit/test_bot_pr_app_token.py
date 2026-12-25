"""CLS2.2/CLS2.3: the three rolling bot-PR workflows push + open/update their
PR with a narrowed GitHub App token, not ``GITHUB_TOKEN``.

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

CLS2.3 fixes two follow-on bugs in that design:

* ``http.extraheader`` is multi-valued, so a single ``GIT_CONFIG_COUNT=1``
  entry only *adds* a second Authorization header after the one
  ``actions/checkout`` already left in the repo's local config -- it never
  replaces it, so the push kept authenticating with ``GITHUB_TOKEN``. The
  push block now resets the header (an empty value at index 0) before
  adding the App token's header (index 1).
* In ``verify-assets-weekly.yml`` and ``verify-assets-daily.yml``, the
  ``app-token`` step's own ``if:`` only covered the push step, not the
  rolling-PR step further down, so a skipped/cancelled push step could
  strand the PR step with an empty ``GH_TOKEN``. The ``app-token`` step's
  ``if:`` is now the OR of both steps' own conditions.
"""

from __future__ import annotations

import os
import re
import subprocess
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


def _norm_cond(cond) -> str:
    """Whitespace-collapsed ``if:`` expression text for substring checks."""
    text = re.sub(r"\s+", "", str(cond or ""))
    return text[3:-2] if text.startswith("${{") and text.endswith("}}") else text


def _strip_leading_always(cond: str) -> str:
    """Drop one leading ``!cancelled() &&`` (or legacy ``always() &&``) conjunct
    (already whitespace-collapsed)."""
    return re.sub(r"^(?:!cancelled\(\)|always\(\))&&", "", cond, count=1)


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_app_token_if_covers_the_push_steps_condition_and_runs_first(
    name, job_id, push_id, pr_id
) -> None:
    """The app-token step must run whenever the push step will -- CLS2.2's
    original invariant, now phrased as "covers" rather than "equals" since
    CLS2.3 widens the app-token condition to also cover the PR step (see
    the OR test below)."""
    steps = _steps(name, job_id)
    app_token = _app_token_step(name, job_id)
    push_step = _step_by_id(name, job_id, push_id)

    app_cond = _norm_cond(app_token.get("if"))
    push_core = _strip_leading_always(_norm_cond(push_step.get("if")))
    assert push_core in app_cond, (name, app_cond, push_core)
    # The push step's !cancelled() guard must still gate the app-token step.
    assert "!cancelled()" in _norm_cond(push_step.get("if")), name
    assert "!cancelled()" in app_cond, name

    app_token_idx = next(i for i, s in enumerate(steps) if s is app_token)
    push_idx = next(i for i, s in enumerate(steps) if s is push_step)
    assert app_token_idx < push_idx, name
    # Directly before: nothing else sits between the mint and the push.
    assert push_idx - app_token_idx == 1, name


# wayback-after-deploy.yml already used `always()` for its app-token step,
# which is unconditionally true and already covers its PR step -- no `if:`
# change was needed there (CLS2.3 scope is daily + weekly only).
WORKFLOWS_WITH_OR_FIX = [w for w in WORKFLOWS if w[0] != "wayback-after-deploy.yml"]


def _strip_wrapping_parens(expr: str) -> str:
    """Strip one layer of parens that wrap the WHOLE expression (not just
    its first operand)."""
    if not (expr.startswith("(") and expr.endswith(")")):
        return expr
    depth = 0
    for i, c in enumerate(expr):
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0 and i != len(expr) - 1:
                return expr  # closes before the end -- not a single wrapping pair
    return expr[1:-1]


def _split_top_level_or(expr: str) -> list[str]:
    """Split on `||` at paren-depth 0 (whitespace-collapsed input)."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    while i < len(expr):
        c = expr[i]
        if c == "(":
            depth += 1
            buf.append(c)
        elif c == ")":
            depth -= 1
            buf.append(c)
        elif c == "|" and depth == 0 and expr[i : i + 2] == "||":
            parts.append("".join(buf))
            buf = []
            i += 1
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS_WITH_OR_FIX)
def test_app_token_if_is_or_of_push_and_pr_conditions(name, job_id, push_id, pr_id) -> None:
    """CLS2.3: the app-token step's `if:` must also cover the rolling-PR
    step, not just the push step, or a skipped/cancelled push step strands
    the PR step with an empty GH_TOKEN.

    Every OR-operand of the PR step's own condition must be covered by the
    app-token condition -- either present there verbatim, or (since the
    push step hasn't run yet at the point app-token's `if:` is evaluated,
    and referencing its not-yet-populated outputs there is an actionlint
    forward-reference error) an output of the push step itself, which is
    already implied because the push step's own condition is one of the
    OR operands here."""
    app_token = _app_token_step(name, job_id)
    push_step = _step_by_id(name, job_id, push_id)
    pr_step = _step_by_id(name, job_id, pr_id)

    app_cond = _norm_cond(app_token.get("if"))
    push_core = _strip_leading_always(_norm_cond(push_step.get("if")))
    pr_core = _strip_wrapping_parens(_strip_leading_always(_norm_cond(pr_step.get("if"))))

    assert push_core in app_cond, (name, app_cond, push_core)
    assert "||" in app_cond, name

    push_output_ref = f"steps.{push_id}.outputs."
    for operand in _split_top_level_or(pr_core):
        covered = operand in app_cond or push_output_ref in operand
        assert covered, (name, "uncovered PR operand", operand, app_cond)

    # !cancelled() appears on the combined condition iff either operand had it.
    had_guard = "!cancelled()" in _norm_cond(push_step.get("if")) or "!cancelled()" in _norm_cond(
        pr_step.get("if")
    )
    assert ("!cancelled()" in app_cond) == had_guard, name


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
    assert pr_step["env"]["GH_TOKEN"] == "${{ steps.app-token.outputs.token || github.token }}", name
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
    assert step["env"]["APP_TOKEN"] == "${{ steps.app-token.outputs.token || github.token }}", name

    lines = run.splitlines()
    basic_lines = [ln for ln in lines if _BASIC_ASSIGNMENT.match(ln)]
    assert len(basic_lines) == 1, f"{name}: expected exactly one base64 basic-auth computation"

    # $APP_TOKEN is only ever read inside that one basic-auth computation.
    other_app_token_lines = [ln for ln in lines if "$APP_TOKEN" in ln and not _BASIC_ASSIGNMENT.match(ln)]
    assert not other_app_token_lines, f"{name}: $APP_TOKEN used outside the base64 computation: {other_app_token_lines}"

    assert "AUTHORIZATION: basic" in run, name
    # CLS2.3: index 0 resets the checkout's extraheader (empty value);
    # index 1 carries the App token's header. A single index would only
    # ADD a second header after actions/checkout's, not replace it.
    assert "GIT_CONFIG_KEY_0=http.https://github.com/.extraheader" in run, name
    assert "GIT_CONFIG_KEY_1=http.https://github.com/.extraheader" in run, name
    assert 'GIT_CONFIG_VALUE_0=""' in run, name
    assert 'GIT_CONFIG_VALUE_1="AUTHORIZATION: basic ${basic}"' in run, name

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
            if line.strip() == 'echo "::add-mask::${basic}"':
                continue  # the sanctioned mask command, not a print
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
    "verify-assets-weekly.yml": {"contents": "write", "issues": "write", "pull-requests": "write"},
    "wayback-after-deploy.yml": {"contents": "write", "issues": "write", "pull-requests": "write"},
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


# CLS2.3: the push block must reset actions/checkout's extraheader (an
# empty value at index 0) before adding the App token's header (index 1),
# immediately `unset`ing all five GIT_CONFIG_* vars right after the push.
_PUSH_BLOCK_RE = re.compile(
    r"export GIT_CONFIG_COUNT=(?P<count>\S+)\n"
    r"[ \t]*export GIT_CONFIG_KEY_0=(?P<key0>\S+)\n"
    r'[ \t]*export GIT_CONFIG_VALUE_0="(?P<value0>[^"\n]*)"\n'
    r"[ \t]*export GIT_CONFIG_KEY_1=(?P<key1>\S+)\n"
    r'[ \t]*export GIT_CONFIG_VALUE_1="(?P<value1>[^"\n]*)"\n'
    r"[ \t]*(?P<push_line>git push origin [^\n]+)\n"
    r"[ \t]*unset (?P<unset_vars>[^\n]+)\n"
)

_EXTRAHEADER_KEY = "http.https://github.com/.extraheader"


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_push_block_resets_extraheader_before_app_token_header(
    name, job_id, push_id, pr_id
) -> None:
    run = _step_by_id(name, job_id, push_id)["run"]
    m = _PUSH_BLOCK_RE.search(run)
    assert m, f"{name}: GIT_CONFIG_* reset-then-App-header block not found directly before the push"

    assert m.group("count") == "2", name
    assert m.group("key0") == _EXTRAHEADER_KEY, name
    assert m.group("key1") == _EXTRAHEADER_KEY, name
    assert m.group("value0") == "", name
    assert m.group("value1") == "AUTHORIZATION: basic ${basic}", name

    unset_vars = set(m.group("unset_vars").split())
    assert unset_vars == {
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_KEY_0",
        "GIT_CONFIG_VALUE_0",
        "GIT_CONFIG_KEY_1",
        "GIT_CONFIG_VALUE_1",
    }, name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_git_config_get_all_returns_reset_then_app_header_last(
    name, job_id, push_id, pr_id, tmp_path
) -> None:
    """Exercises the real `git config --get-all` behavior: a checkout-style
    header already in local config, then the workflow's own GIT_CONFIG_*
    values applied as env vars for one `git config` read -- same mechanism
    the push command itself relies on."""
    run = _step_by_id(name, job_id, push_id)["run"]
    m = _PUSH_BLOCK_RE.search(run)
    assert m, f"{name}: GIT_CONFIG_* reset-then-App-header block not found"

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    checkout_header = "AUTHORIZATION: basic Y2hlY2tvdXQtdG9rZW4="
    subprocess.run(
        ["git", "config", "--add", _EXTRAHEADER_KEY, checkout_header],
        cwd=repo,
        check=True,
    )

    basic = "QVBQLVRPS0VOLWJhc2U2NA=="
    value1 = m.group("value1").replace("${basic}", basic)
    env = dict(os.environ)
    env["GIT_CONFIG_COUNT"] = m.group("count")
    env["GIT_CONFIG_KEY_0"] = m.group("key0")
    env["GIT_CONFIG_VALUE_0"] = m.group("value0")
    env["GIT_CONFIG_KEY_1"] = m.group("key1")
    env["GIT_CONFIG_VALUE_1"] = value1

    result = subprocess.run(
        ["git", "config", "--get-all", _EXTRAHEADER_KEY],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    values = result.stdout.splitlines()

    assert values[0] == checkout_header, (name, values)
    assert values[-2:] == ["", f"AUTHORIZATION: basic {basic}"], (name, values)


# --------------------------------------------------------------------------
# CLS2.4: a failed App-token mint must not mute the integrity alerts; the
# token is minted only when something will be pushed; and the push/PR steps
# fall back to GITHUB_TOKEN when the mint did not succeed.
# --------------------------------------------------------------------------

FALLBACK_EXPR = "${{ steps.app-token.outputs.token || github.token }}"
FAILURE_ALERT_COND = "!cancelled()&&steps.app-token.outcome=='failure'"


def _steps_after_token(name: str, job_id: str) -> list[dict]:
    steps = _steps(name, job_id)
    idx = next(i for i, s in enumerate(steps) if s.get("id") == "app-token")
    return steps[idx + 1 :]


def _post_mint_steps(name: str, job_id: str) -> list[dict]:
    """The mint step itself plus every step after it."""
    steps = _steps(name, job_id)
    idx = next(i for i, s in enumerate(steps) if s.get("id") == "app-token")
    return steps[idx:]


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_every_step_after_the_token_step_runs_on_not_cancelled(
    name, job_id, push_id, pr_id
) -> None:
    """A hard-failed mint must not skip any later step (default `success()`),
    least of all the issue-opening integrity alerts; a cancelled run must not
    run them either, so the guard is `!cancelled()`, never a bare `always()`."""
    after = _post_mint_steps(name, job_id)
    assert len(after) > 1, name
    for step in after:
        cond = _norm_cond(step.get("if"))
        where = (name, step.get("name"), step.get("if"))
        assert cond.startswith("!cancelled()"), where
        assert "always()" not in cond, where


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_issue_opening_steps_after_the_token_step_run_on_not_cancelled(
    name, job_id, push_id, pr_id
) -> None:
    issue_steps = [s for s in _steps_after_token(name, job_id) if "gh issue" in str(s.get("run"))]
    assert issue_steps, name
    if name == "verify-assets-daily.yml":
        assert len(issue_steps) >= 5, "overlay, tamper, signing failed, signing stale, token alert"
    for step in issue_steps:
        cond = _norm_cond(step.get("if"))
        assert cond.startswith("!cancelled()") and "always()" not in cond, (name, step.get("name"))


def _failure_alert_steps(name: str, job_id: str) -> list[dict]:
    return [
        s for s in _steps(name, job_id) if _norm_cond(s.get("if")) == FAILURE_ALERT_COND
    ]


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_token_failure_raises_its_own_deduplicated_alert(name, job_id, push_id, pr_id) -> None:
    alerts = _failure_alert_steps(name, job_id)
    assert len(alerts) == 1, name
    alert = alerts[0]
    steps = _steps(name, job_id)
    assert steps.index(alert) > steps.index(_app_token_step(name, job_id)), name

    assert alert["env"]["GH_TOKEN"] == "${{ secrets.GITHUB_TOKEN }}", name
    blob = str(alert)
    assert "steps.app-token.outputs" not in blob, name
    assert "github.token" not in blob, name

    run = alert["run"]
    assert "bot-app-token-failed" in run, name
    assert "gh issue list" in run and "gh issue create" in run, name  # dedup guard + open
    assert "RUN_URL" in run and "actions/runs/" in str(alert["env"]["RUN_URL"]), name
    assert "--title" in run and name.removesuffix(".yml") in run, name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_token_step_is_not_bare_always_and_covers_its_consumers(
    name, job_id, push_id, pr_id
) -> None:
    app_token = _app_token_step(name, job_id)
    app_cond = _norm_cond(app_token.get("if"))
    assert app_cond and app_cond not in ("always()", "!cancelled()"), name
    assert app_cond.startswith("!cancelled()") and "always()" not in app_cond, name

    consumers = [
        s
        for s in _steps(name, job_id)
        if "steps.app-token.outputs.token" in (str(s.get("env") or {}) + str(s.get("run") or ""))
    ]
    assert len(consumers) == 2, name
    push_output_ref = f"steps.{push_id}.outputs."
    for consumer in consumers:
        full = _norm_cond(consumer.get("if"))
        # Not vacuous: a consumer with no condition at all must fail, not match trivially.
        assert full, (name, "token consumer has an empty if:", consumer.get("name"))
        guard = "!cancelled()"
        assert full.startswith(guard) and guard in app_cond, (name, full, app_cond)
        core = _strip_wrapping_parens(_strip_leading_always(full))
        for operand in _split_top_level_or(core) if core else []:
            assert operand, (name, "empty operand", full)
            assert operand in app_cond or push_output_ref in operand, (name, operand, app_cond)


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_push_and_pr_steps_fall_back_to_the_workflow_token(name, job_id, push_id, pr_id) -> None:
    push_step = _step_by_id(name, job_id, push_id)
    pr_step = _pr_step(name, job_id, push_id, pr_id)
    assert push_step["env"]["APP_TOKEN"] == FALLBACK_EXPR, name
    assert pr_step["env"]["GH_TOKEN"] == FALLBACK_EXPR, name
    for step in (push_step, pr_step):
        assert step["env"]["MINT_OUTCOME"] == "${{ steps.app-token.outcome }}", name
        run = step["run"]
        assert 'MINT_OUTCOME" != "success"' in run, name
        assert "required checks will not run" in run, name
        # The note never carries token material.
        for line in run.splitlines():
            if "required checks will not run" in line:
                assert "$APP_TOKEN" not in line and "GH_TOKEN" not in line, name


# --------------------------------------------------------------------------
# CLS2.5: mask the encoded credential, grant the alert its permission, and
# keep a failed mint from turning the fallback push's run red.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_encoded_basic_credential_is_masked_on_the_next_line(
    name, job_id, push_id, pr_id
) -> None:
    lines = [ln.strip() for ln in _step_by_id(name, job_id, push_id)["run"].splitlines()]
    idx = [i for i, ln in enumerate(lines) if ln.startswith("basic=")]
    assert len(idx) == 1, name
    assert lines[idx[0] + 1] == 'echo "::add-mask::${basic}"', name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_alert_job_has_issues_write_and_nothing_else_changed(
    name, job_id, push_id, pr_id
) -> None:
    doc = _load(name)
    alert_jobs = [
        jid
        for jid, job in doc["jobs"].items()
        if any(_norm_cond(s.get("if")) == FAILURE_ALERT_COND for s in job["steps"])
    ]
    assert alert_jobs == [job_id], name
    job = doc["jobs"][job_id]
    effective = job.get("permissions", doc.get("permissions")) or {}
    assert effective.get("issues") == "write", name
    assert effective == EXPECTED_PERMISSIONS[name], name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_mint_step_is_continue_on_error_and_alert_keys_on_outcome(
    name, job_id, push_id, pr_id
) -> None:
    assert _app_token_step(name, job_id).get("continue-on-error") is True, name
    alerts = _failure_alert_steps(name, job_id)
    assert len(alerts) == 1 and "steps.app-token.outcome" in str(alerts[0]["if"]), name
    assert "steps.app-token.conclusion" not in str(alerts[0]["if"]), name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_no_comment_describes_the_token_step_as_if_always(name, job_id, push_id, pr_id) -> None:
    text = (WORKFLOWS_DIR / name).read_text()
    for ln in text.splitlines():
        if ln.lstrip().startswith("#"):
            assert "``if: always()`` ensures the commit-back" not in ln, name
            assert "every later step runs on `always()`" not in ln, name


@pytest.mark.parametrize("name,job_id,push_id,pr_id", WORKFLOWS)
def test_no_comment_claims_always_for_post_mint_steps(name, job_id, push_id, pr_id) -> None:
    """Post-mint steps run on `!cancelled()` now; comments must not say `always()`
    describes them (the pdf/poll workflows are out of scope here)."""
    text = (WORKFLOWS_DIR / name).read_text()
    for ln in text.splitlines():
        if ln.lstrip().startswith("#"):
            assert "already gated on `always()`" not in ln, (name, ln)
            assert "Later steps use always()" not in ln, (name, ln)
            assert "always(): a failed" not in ln, (name, ln)
            assert "own ``if: always()``" not in ln, (name, ln)
            assert "``if: always()``" not in ln, (name, ln)
