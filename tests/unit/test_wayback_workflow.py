"""Tests for ``.github/workflows/wayback-after-deploy.yml``.

Locks in the fixes from PR #65 review (H2/H3/H4/L3/L4):

* H2: commit-back step must ``git add`` BEFORE diff-checking so newly
  created (untracked) history files trigger a commit.
* H3: commit-back step has ``if: !cancelled()`` so per-URL failures still
  persist freshness state.
* H4: commit-back step ``git pull --rebase`` before ``git push`` so a
  concurrent registry writer doesn't lose to a non-fast-forward.
* L3: path filter is narrowed from ``web/**`` to only paths that affect
  the rendered public site (no state.md/docs sweeps trigger Wayback).
* L4: CFWB dependency is documented in the file header.
"""

from __future__ import annotations

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "wayback-after-deploy.yml"


def _load() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def _commit_back_step() -> dict:
    """Return the dict for the 'Commit updated wayback-history.json' step."""
    steps = _load()["jobs"]["wayback-save"]["steps"]
    for step in steps:
        if "Commit updated wayback-history.json" in (step.get("name") or ""):
            return step
    raise AssertionError("commit-back step not found")


def test_workflow_yaml_parses() -> None:
    """Guards against indent drift / typos."""
    _load()


def test_commit_step_has_if_always() -> None:
    """H3: commit-back must run even when the prior step emitted warnings."""
    step = _commit_back_step()
    assert step.get("if") == "${{ !cancelled() }}", (
        "H3: commit-back step must use `if: !cancelled()` so per-URL warnings "
        "do not skip the freshness-state persistence"
    )


def test_commit_step_stages_before_diff_check() -> None:
    """H2: ``git add`` must precede the diff check.

    ``git diff --quiet <path>`` does NOT detect untracked (newly
    created) files. The first run of the script writes a new
    ``data/wayback-history.json`` from scratch — without the stage
    step the diff says "no change" and freshness state never gets
    committed back.
    """
    step = _commit_back_step()
    run = step["run"]
    add_idx = run.find("git add data/wayback-history.json")
    diff_idx = run.find("git diff --cached --quiet")
    assert add_idx >= 0, "expected `git add data/wayback-history.json` in commit step"
    assert diff_idx >= 0, (
        "expected `git diff --cached --quiet` in commit step (H2: --cached "
        "after staging, not plain `git diff` which misses untracked files)"
    )
    assert add_idx < diff_idx, (
        "H2: `git add` must precede the diff check so new files are not "
        "silently ignored"
    )


def _step(name_part: str) -> dict:
    steps = _load()["jobs"]["wayback-save"]["steps"]
    for step in steps:
        if name_part in (step.get("name") or ""):
            return step
    raise AssertionError(f"step containing {name_part!r} not found")


def test_commit_step_pushes_only_to_the_rolling_branch() -> None:
    """Replaces the old H4 rebase-then-push-to-main test.

    A ruleset on main rejects the bot's direct push, so history goes to
    the rolling ``wayback/history`` branch: fast-forward only, never
    main, never forced.
    """
    run = _commit_back_step()["run"]
    pushes = [
        ln
        for ln in run.splitlines()
        if "git push" in ln and not ln.lstrip().startswith("#")
    ]
    assert len(pushes) == 1, "expected exactly one git push in the commit step"
    push = pushes[0]
    assert "refs/heads/${WAYBACK_BRANCH}" in push
    assert "wayback/history" in str(_commit_back_step().get("env", {}))
    assert "main" not in push
    # ``git checkout --force`` elsewhere only discards the local tree; the
    # push itself must never be forced.
    for flag in ("--force", "--force-with-lease", " -f ", "+refs", ":+"):
        assert flag not in push, f"never force-push: found {flag!r}"


def test_commit_step_no_longer_rebases_onto_main() -> None:
    """Replaces the old rebase-before-staging test: nothing pulls main."""
    run = _commit_back_step()["run"]
    assert "git pull" not in run
    assert "origin main" not in run


def test_commit_step_builds_on_branch_tip_when_it_exists() -> None:
    """The commit lands on the branch tip (or HEAD when the branch is new)."""
    run = _commit_back_step()["run"]
    assert "git ls-remote --exit-code --heads origin" in run
    assert "FETCH_HEAD" in run
    ls_idx = run.find("git ls-remote")
    add_idx = run.find("git add data/wayback-history.json")
    assert 0 <= ls_idx < add_idx


def test_history_is_read_from_branch_tip_when_branch_exists() -> None:
    """The save step reads history from wayback/history's tip, so a run never
    re-saves URLs whose history is still awaiting merge."""
    steps = _load()["jobs"]["wayback-save"]["steps"]
    names = [s.get("name") or "" for s in steps]
    seed = _step("Read history from wayback/history")
    run = seed["run"]
    assert "git ls-remote --exit-code --heads origin" in run
    assert "refs/heads/${WAYBACK_BRANCH}" in run
    assert "data/wayback-history.json" in run
    # exit 2 = no branch; any other error fails loudly
    assert "2)" in run and "exit 1" in run
    assert names.index(seed["name"]) < next(
        i for i, n in enumerate(names) if "Submit live sitemap" in n
    )


def test_pr_step_opens_one_pr_only_when_none_is_open() -> None:
    step = _step("open wayback/history PR")
    run = step["run"]
    assert "gh pr list" in run and "--head" in run and "--base main" in run
    assert "--state open" in run
    list_idx = run.find("gh pr list")
    create_idx = run.find("gh pr create")
    assert 0 <= list_idx < create_idx
    assert "--label needs-operator" in run
    # CLS2.2: the rolling PR is now opened with the narrowed App token (not
    # GITHUB_TOKEN), so its pull_request event actually starts the required
    # check -- see tests/unit/test_bot_pr_app_token.py.
    assert step["env"]["GH_TOKEN"] == "${{ steps.app-token.outputs.token || github.token }}"
    assert "!cancelled()" in step["if"] and "always()" not in step["if"]


def test_permissions_allow_pr_but_not_more() -> None:
    perms = _load()["permissions"]
    assert perms["pull-requests"] == "write"
    assert perms["contents"] == "write"


def test_header_does_not_claim_history_goes_to_main() -> None:
    text = WORKFLOW.read_text()
    assert "committed\n# back to the repo" not in text
    assert "wayback/history" in text
    assert "write to main (mirrors" not in text
    assert "git push origin main" not in text


def test_commit_step_guards_against_missing_history_file() -> None:
    """Hotfix 2026-05-17: guard `git add` on missing history file.

    The first real run of the workflow (merge 21886ca)
    failed with ``fatal: pathspec 'data/wayback-history.json' did not
    match any files`` because the sitemap fetch was 403'd by CF (UA
    blocked) — wayback_save.py exits 0 with no history file created,
    then ``git add`` on the missing path exits 128.

    The guard must be:
        if [ ! -f data/wayback-history.json ]; then
            echo "[wayback] no history file produced this run; ..."
            exit 0
        fi

    The guard must appear BEFORE the ``git add`` so a missing file
    short-circuits to a graceful no-op.
    """
    step = _commit_back_step()
    run = step["run"]
    guard_idx = run.find("[ ! -f data/wayback-history.json ]")
    add_idx = run.find("git add data/wayback-history.json")
    assert guard_idx >= 0, (
        "expected `[ ! -f data/wayback-history.json ]` guard before staging"
    )
    assert add_idx >= 0, "expected `git add` in commit step"
    assert guard_idx < add_idx, (
        "hotfix: missing-file guard must precede `git add` so a "
        "no-save-this-run path short-circuits to exit 0"
    )


def test_triggers_are_release_cron_and_dispatch_only() -> None:
    """Cadence change (2026-05-17): no push trigger.

    Operator removed the per-push trigger because Wayback's actual
    wall-clock is 30-90 min per run (Wayback's save endpoint takes
    10-30s per URL; script delay is only 2s — Wayback latency is the
    dominant cost). At 1 GHA min per real minute, every render-
    affecting push was burning 30-90 GHA min for trivial benefit.

    Cadence now:
      * ``release: published`` — formal version cuts
      * weekly schedule — drift-catcher between releases (24h
        freshness gate skips most URLs)
      * ``workflow_dispatch`` — manual

    The ``push`` trigger MUST be absent (regression guard).
    """
    data = _load()
    on_block = data.get("on") or data.get(True)
    assert on_block, "workflow must define triggers"

    # Required triggers
    assert "release" in on_block, "expected `release: published` trigger"
    release_types = on_block["release"].get("types", [])
    assert "published" in release_types, (
        "release trigger must be gated to `types: [published]`"
    )

    assert "schedule" in on_block, "expected weekly drift-catcher schedule"
    cron_list = on_block["schedule"]
    assert any("cron" in entry for entry in cron_list), (
        "schedule block must define at least one cron expression"
    )

    assert "workflow_dispatch" in on_block, (
        "workflow_dispatch must remain for manual operator runs"
    )

    # Regression guard: no per-push trigger
    assert "push" not in on_block, (
        "The `push` trigger was removed to bound GHA minute cost; "
        "do not re-introduce without reading the cadence-change rationale "
        "in the workflow file's header comment"
    )


def test_workflow_documents_cfwb_dependency() -> None:
    """L4: file header must explain the CF Workers Builds timing dep."""
    text = WORKFLOW.read_text()
    assert "CF Workers Builds" in text or "CFWB" in text, (
        "L4: the 5-min sleep is timed against the CF Workers Builds "
        "dashboard pipeline — this should be documented inline so a "
        "future operator doesn't assume it ties to deploy-cf.yml"
    )


def test_workflow_uses_pinned_action_shas() -> None:
    """SEC-001: pinned to commit SHAs, not tag refs."""
    text = WORKFLOW.read_text()
    assert "actions/checkout@de0fac2e4500dabe0009e67214ff5f5447ce83dd" in text
    assert "actions/setup-python@a309ff8b426b58ec0e2a45f0f869d46889d02405" in text


def test_a_new_run_never_cancels_one_in_progress() -> None:
    """A run takes hours; cancel-in-progress: true cancelled most runs
    before they finished. One group keeps the commit-back serialised, and
    GitHub keeps at most one pending run per group, so bursts don't queue."""
    concurrency = _load()["concurrency"]
    assert concurrency["group"] == "wayback-after-deploy"
    assert concurrency["cancel-in-progress"] is False


def _save_cmd() -> str:
    return _step("Submit live sitemap URLs to Wayback")["run"]


def _flag(name: str) -> str:
    tokens = _save_cmd().replace("\\\n", " ").split()
    assert name in tokens, f"{name} missing from the save command"
    return tokens[tokens.index(name) + 1]


def test_save_run_fits_the_job_timeout_budget() -> None:
    """225 URLs at the measured worst case (67 s save + 5 s delay = 72 s)
    must fit within 75 % of the job timeout."""
    max_urls = int(_flag("--max-urls"))
    timeout_min = _load()["jobs"]["wayback-save"]["timeout-minutes"]
    assert max_urls == 225
    assert max_urls * 72 <= 0.75 * timeout_min * 60


def test_save_delay_is_at_least_the_measured_minimum() -> None:
    assert int(_flag("--delay-seconds")) >= 5


def test_weekly_window_sits_between_two_and_three_weeks() -> None:
    """A full pass is 3 weekly runs: a saved URL stays fresh for the next
    two runs (14 days) and is stale before the third (21 days)."""
    env = _step("Submit live sitemap URLs to Wayback").get("env") or {}
    expr = env.get("WINDOW_HOURS", "")
    assert "||" in expr, "WINDOW_HOURS must come from the step env"
    weekly = int(expr.split("||")[1].replace("}}", "").strip().strip("'"))
    assert 14 * 24 < weekly < 21 * 24


def test_window_hours_comes_from_env_with_release_24() -> None:
    step = _step("Submit live sitemap URLs to Wayback")
    assert (
        (step.get("env") or {}).get("WINDOW_HOURS")
        == "${{ github.event_name == 'release' && '24' || '480' }}"
    )
    assert _flag("--window-hours") == '"$WINDOW_HOURS"'


def test_deploy_wait_runs_on_release_runs() -> None:
    """The workflow has no ``push`` trigger, so a wait gated on ``push`` never
    runs. A release-triggered run is the one that can race the deploy."""
    steps = _load()["jobs"]["wayback-save"]["steps"]
    wait = next(s for s in steps if "Wait for CF Workers Builds" in (s.get("name") or ""))
    assert wait.get("if") == "github.event_name == 'release'"


def test_header_does_not_call_an_unread_sitemap_a_soft_failure() -> None:
    """The save script fails the run when the sitemap can't be read, so the
    header must not describe that as a soft failure that exits 0."""
    text = WORKFLOW.read_text()
    assert "soft-\n# failure: the script logs the issue and exits 0" not in text
    assert "sitemap unreachable, IA outage) is a soft" not in text
