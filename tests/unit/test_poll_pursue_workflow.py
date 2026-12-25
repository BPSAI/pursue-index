"""Tests for ``.github/workflows/poll-pursue.yml``.

The workflow is the wiring between the CSV poll, the new PDF-fetch
health check, and the GH-issue alert pipeline. We can't run the cron
in unit tests, but we *can* pin the file's structure so a careless
edit can't silently disable an alert path.

Constraints:

- The workflow must be valid YAML (typo / indent guard).
- The PDF-fetch health check step must exist and run AFTER the CSV
  poll step (so a hard failure in the CSV step doesn't suppress the
  PDF surveillance lane via early-step ordering).
- The PDF-failure issue step must be gated on the health step's
  `outcome == 'failure'`, NOT on the CSV poll's outputs (the two
  alert paths must not bleed into each other — a CSV-changed event
  should not also open a PDF-health issue).
- The propagate-failure step must include the PDF outcome so a
  PDF-only failure still goes red.
"""

from __future__ import annotations

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "poll-pursue.yml"


def _load_jobs() -> dict:
    """Return the workflow's full ``jobs`` map."""
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]


def _load_steps() -> list[dict]:
    """Return the poll job's step list for ordered assertions."""
    return _load_jobs()["poll"]["steps"]


def _contains_token(node: object, token: str) -> bool:
    """True if ``token`` appears anywhere in the parsed (comment-free)
    structure ``node`` — keys, scalar values, nested lists/dicts. Used to
    prove a secret name is *absent* from a job's parsed body (comments are
    stripped by ``safe_load``, so a documenting ``# ... R2_ACCESS_KEY_ID``
    header can't produce a false positive)."""
    if isinstance(node, dict):
        return any(
            token in str(k) or _contains_token(v, token) for k, v in node.items()
        )
    if isinstance(node, list):
        return any(_contains_token(v, token) for v in node)
    return token in str(node)


def _step_index(steps: list[dict], needle: str) -> int:
    """First step where `needle` appears in `name`, `id`, or `run`."""
    for i, s in enumerate(steps):
        haystack = " ".join(
            str(s.get(k, "")) for k in ("name", "id", "uses", "run")
        )
        if needle in haystack:
            return i
    return -1


def test_poll_pursue_yaml_parses() -> None:
    """yaml.safe_load must succeed AND the trigger block must be wired.

    PyYAML 1.1 silently casts unquoted ``on:`` to Python ``True``, so a
    plain ``safe_load`` succeeds even when the trigger block is empty
    or malformed. Drill into the trigger map to confirm both
    ``schedule`` and ``workflow_dispatch`` are present and the cron
    expression is non-empty.
    """
    data = yaml.safe_load(WORKFLOW.read_text())

    # PyYAML 1.1 may key the unquoted ``on:`` block under True (bool) or "on" (str).
    triggers = data.get("on") if "on" in data else data.get(True)
    assert triggers is not None, "workflow has no trigger block"
    assert "schedule" in triggers, "workflow missing 'schedule' trigger"
    assert "workflow_dispatch" in triggers, "workflow missing 'workflow_dispatch' trigger"

    schedule = triggers["schedule"]
    # ``schedule`` is a list of dicts each with a ``cron`` key.
    assert isinstance(schedule, list) and schedule, "schedule must be a non-empty list"
    cron_expr = schedule[0].get("cron", "")
    assert cron_expr, "cron expression must be non-empty"


def test_pdf_health_step_runs_after_csv_poll() -> None:
    """PDF check runs after the CSV poll. If we ever flip the order,
    a hard CSV-step crash could prevent PDF surveillance from running
    at all (continue-on-error doesn't help if the *workflow* exits)."""
    steps = _load_steps()
    poll_idx = _step_index(steps, "Run poll")
    pdf_idx = _step_index(steps, "Run PDF-fetch health check")
    assert poll_idx >= 0, "CSV poll step missing"
    assert pdf_idx >= 0, "PDF health step missing"
    assert pdf_idx > poll_idx, "PDF check must run after CSV poll"


def test_pdf_health_step_is_continue_on_error() -> None:
    """Without continue-on-error, a non-zero exit short-circuits the
    issue-opening step and the operator never gets paged."""
    steps = _load_steps()
    pdf_idx = _step_index(steps, "Run PDF-fetch health check")
    assert pdf_idx >= 0
    assert steps[pdf_idx].get("continue-on-error") is True


def test_pdf_health_runs_regardless_of_earlier_failures() -> None:
    """2026-05-10: without an explicit `if`, GitHub's
    default `success()` gate skips this step if any earlier non-
    continue-on-error step (like `gh issue create` for CSV) failed.
    That defeats the entire independent-PDF-surveillance design.
    `if: always()` keeps the lane truly independent."""
    steps = _load_steps()
    pdf_idx = _step_index(steps, "Run PDF-fetch health check")
    assert pdf_idx >= 0
    if_clause = steps[pdf_idx].get("if", "")
    # Accept either form GitHub recognizes as "always run".
    assert "always" in if_clause or "!cancelled" in if_clause, (
        f"PDF health step must run unconditionally (always() / !cancelled()), "
        f"got if={if_clause!r}"
    )


def test_pdf_failure_issue_is_gated_on_pdf_outcome_only() -> None:
    """The PDF-health issue must NOT fire on CSV outputs and the
    CSV-tranche issue must NOT fire on PDF outputs. The two
    surveillance lanes share the alert pipeline but stay independent."""
    steps = _load_steps()
    pdf_issue_idx = _step_index(steps, "Open pdf-health-failure issue")
    assert pdf_issue_idx >= 0, "PDF-failure issue step missing"

    condition = steps[pdf_issue_idx].get("if", "")
    assert "pdf_health" in condition, "PDF issue must reference pdf_health step"
    assert "steps.poll.outputs" not in condition, (
        "PDF issue must not be gated on CSV poll outputs (would conflate alert lanes)"
    )

    # And the inverse: the CSV-failure issue must NOT mention the PDF step.
    csv_fail_idx = _step_index(steps, "Open tranche-poll-failure issue")
    csv_condition = steps[csv_fail_idx].get("if", "")
    assert "pdf_health" not in csv_condition, (
        "CSV-failure issue must not be gated on PDF health (would bleed lanes)"
    )


def test_propagate_failure_covers_pdf_outcome() -> None:
    """If we don't propagate the PDF outcome to the workflow exit code,
    a green checkmark could ship while PDF surveillance was broken."""
    steps = _load_steps()
    propagate_idx = _step_index(steps, "Propagate failure exit code")
    assert propagate_idx >= 0
    condition = steps[propagate_idx].get("if", "")
    assert "pdf_health" in condition
    # CSV failure must still propagate too — don't accidentally drop it.
    assert "steps.poll" in condition


def test_pdf_health_label_created_in_label_seed_step() -> None:
    """`gh issue create --label foo` errors if the label doesn't exist;
    the label-seed step must include the new label name and apply
    --force so it's idempotent across cron re-runs."""
    steps = _load_steps()
    label_idx = _step_index(steps, "Ensure issue labels exist")
    assert label_idx >= 0
    run_block = steps[label_idx].get("run", "")
    # The new label must be created…
    assert "pdf-health-failure" in run_block
    # …and the gh-label-create call for it must use --force (idempotent).
    # Find the snippet of the run block that creates this specific label.
    after = run_block.split("pdf-health-failure", 1)[1]
    # `gh label create` blocks are short; the --force flag should appear
    # within ~10 lines of the label name.
    snippet = "\n".join(after.split("\n")[:10])
    assert "--force" in snippet


def test_pdf_health_issue_step_has_dedup_guard() -> None:
    """Without a search-before-create guard, every failing 6h cron tick
    opens a *new* pdf-health-failure issue. After 24 hours of an outage
    the operator has 4 duplicate issues and the alert lane is noisy
    enough to be ignored.

    The guard pattern: ``gh issue list --label pdf-health-failure
    --state open ...`` must appear before ``gh issue create`` within
    the same step's run block.
    """
    steps = _load_steps()
    pdf_issue_idx = _step_index(steps, "Open pdf-health-failure issue")
    assert pdf_issue_idx >= 0, "PDF-failure issue step missing"
    run_block = steps[pdf_issue_idx].get("run", "")

    list_pos = run_block.find("gh issue list")
    create_pos = run_block.find("gh issue create")
    assert list_pos >= 0, "PDF issue step missing 'gh issue list' dedup probe"
    assert create_pos >= 0, "PDF issue step missing 'gh issue create'"
    assert list_pos < create_pos, (
        "dedup probe ('gh issue list') must run BEFORE 'gh issue create'"
    )
    assert "pdf-health-failure" in run_block[:list_pos + 200]


def test_pdf_health_step_invokes_dedicated_script() -> None:
    """The workflow runs the bare script (not the typer CLI) because
    the lean `requirements-poll.txt` install doesn't carry typer/rich.
    Pin that — flipping it back to `pursue ops pdf-health` would crash
    on a missing dep at the first cron tick."""
    steps = _load_steps()
    pdf_idx = _step_index(steps, "Run PDF-fetch health check")
    run_block = steps[pdf_idx].get("run", "")
    assert "scripts/pdf_health_check.py" in run_block


# ---------------------------------------------------------------------------
# Snapshot + diff lane. The credential-free generator job.
# ---------------------------------------------------------------------------


def test_snapshot_job_exists() -> None:
    """The offline snapshot+diff generator runs as its OWN job, not a
    step welded into the credentialed `poll` job — that separation is
    what keeps R2/CF secrets out of the generator's runner."""
    jobs = _load_jobs()
    assert "snapshot" in jobs, "snapshot job missing from workflow"


def test_snapshot_job_has_no_r2_cf_secrets() -> None:
    """AC1 — the snapshot job's body must contain NO R2/CF write
    credentials. Scans the whole parsed job (job + step env, run blocks),
    a superset of the `env:` block the AC names. Comments are stripped by
    safe_load, so the documenting header naming these secrets can't trip
    this."""
    snapshot = _load_jobs()["snapshot"]
    for secret in ("R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "CF_ACCOUNT_ID"):
        assert not _contains_token(snapshot, secret), (
            f"snapshot job must not reference {secret} (credential isolation)"
        )


def test_snapshot_job_runs_only_on_detected_change() -> None:
    """AC2 — gated on the poll job's `status == 'changed'` output. On an
    unchanged/failed poll there is no new side to snapshot."""
    snapshot = _load_jobs()["snapshot"]
    if_clause = str(snapshot.get("if", ""))
    assert "needs.poll.outputs.status" in if_clause
    assert "changed" in if_clause


def test_snapshot_job_survives_unrelated_poll_failure() -> None:
    """The poll job deliberately ``exit 1``s on a PDF-health-sentinel failure
    (an independent surveillance lane). With a bare ``needs: poll`` gate,
    GitHub treats the job ``if`` as implicitly ``success() && …`` — so a
    CSV-changed run where only the PDF lane failed would SKIP the snapshot,
    losing the credential-free snapshot for exactly the detected change this
    job exists to preserve. The gate must use ``always()`` to decouple from
    the poll job's overall result while still gating on the detected change."""
    if_clause = str(_load_jobs()["snapshot"].get("if", ""))
    assert "always()" in if_clause, (
        "snapshot job `if` must use always() so an unrelated poll-step "
        "failure (e.g. PDF health) does not skip the snapshot"
    )
    # Still gated on the detected change — always() must not run it on no-change.
    assert "needs.poll.outputs.status" in if_clause and "changed" in if_clause


def test_snapshot_job_runs_generator_and_commits() -> None:
    """AC2 — a step invokes the generator script and a step commits
    the snapshot + diff JSON. Like pdf_health, it runs the bare script
    (lean requirements-poll.txt has no typer/rich)."""
    steps = _load_jobs()["snapshot"]["steps"]
    blob = " ".join(str(s.get("run", "")) for s in steps)
    assert "scripts/poll_snapshot.py" in blob, "snapshot job must run the generator"
    assert "git commit" in blob and "git push" in blob, "snapshot job must commit + push"
    # The committed artifacts are the canonical + public snapshot mirrors.
    assert "data/manifests/snapshots" in blob
    assert "web/public/data/snapshots" in blob


def test_snapshot_job_serializes_on_registry_writers_group() -> None:
    """Serialization: the snapshot job pushes to main, so it must not race
    the poll job's sha/bytes commit. Cross-run serialization comes from the
    workflow-level `pursue-registry-writers` concurrency group (the whole
    workflow is bound to it); intra-run ordering comes from `needs: poll`,
    which also makes the poll outputs available. A redundant job-level
    concurrency of the SAME group is deliberately omitted — it would
    deadlock against the workflow-level lock."""
    data = yaml.safe_load(WORKFLOW.read_text())
    assert data["concurrency"]["group"] == "pursue-registry-writers"
    snapshot = data["jobs"]["snapshot"]
    needs = snapshot.get("needs", [])
    needs = [needs] if isinstance(needs, str) else needs
    assert "poll" in needs, "snapshot job must `needs: poll` to serialize after it"


def test_poll_job_exposes_outputs_for_snapshot() -> None:
    """For `needs.poll.outputs.*` to resolve, the poll job must promote its
    step outputs to job-level outputs. Without this the snapshot gate is
    always empty and never fires."""
    poll = _load_jobs()["poll"]
    outputs = poll.get("outputs", {})
    assert "status" in outputs, "poll job must expose `status` output"
    assert "new_sha" in outputs, "poll job must expose `new_sha` output"


# ---------------------------------------------------------------------------
# Surface the classify_tranche verdict. The snapshot job
# computes the verdict, commits a diff+verdict JSON artifact, and appends the
# verdict to the existing tranche-detected issue located by new_sha.
# ---------------------------------------------------------------------------


def _snapshot_steps() -> list[dict]:
    return _load_jobs()["snapshot"]["steps"]


def test_snapshot_generate_step_writes_diff_artifact() -> None:
    """AC1 — the generate step must pass ``--diff-out`` so the generator
    persists the diff+verdict JSON artifact (not just the kv log line)."""
    blob = " ".join(str(s.get("run", "")) for s in _snapshot_steps())
    assert "scripts/poll_snapshot.py" in blob
    assert "--diff-out" in blob, "generate step must write the verdict artifact"


def test_snapshot_commit_step_includes_diff_artifact() -> None:
    """AC1 — the diff+verdict JSON must be committed alongside the snapshot
    mirrors. The committed artifact path must be the same one written via
    --diff-out (a single source of truth, not two divergent paths)."""
    steps = _snapshot_steps()
    blob = " ".join(str(s.get("run", "")) for s in steps)
    # Pull the --diff-out path and assert it's both written and git-added.
    tokens = blob.split()
    diff_out = tokens[tokens.index("--diff-out") + 1].strip('"').strip("'")
    assert diff_out, "no --diff-out path found"
    # The committed mirror dir that holds the artifact must be git-added.
    assert "git add" in blob
    # The artifact path (or its parent dir) must appear in a git add.
    add_region = blob.split("git add", 1)[1]
    parent = diff_out.rsplit("/", 1)[0]
    assert diff_out in add_region or parent in add_region, (
        "diff+verdict artifact must be committed (git add of its path/dir)"
    )


def test_snapshot_job_comments_verdict_on_issue_by_new_sha() -> None:
    """AC2 — a step appends the verdict to the existing tranche-detected
    issue, located by new_sha (gh issue list + gh issue comment/edit).
    Tested structurally — no live GitHub call."""
    steps = _snapshot_steps()
    idx = _step_index(steps, "Append verdict")
    assert idx >= 0, "snapshot job missing a verdict-comment step"
    step = steps[idx]
    run_block = str(step.get("run", ""))
    # Locates the issue by new_sha, then comments/edits it.
    assert "new_sha" in str(step.get("env", "")) + run_block, (
        "verdict step must locate the issue by new_sha"
    )
    assert "gh issue list" in run_block, "must locate the existing issue"
    assert "gh issue comment" in run_block or "gh issue edit" in run_block, (
        "verdict step must append to the existing issue (comment/edit)"
    )
    # The comment must carry the verdict artifact / rendered summary.
    assert "diff" in run_block.lower() or "verdict" in run_block.lower()


def test_snapshot_verdict_step_keeps_early_alert_intact() -> None:
    """The verdict is ADDED to the existing issue, not a replacement for the
    early tranche-detected alert: the verdict step must NOT call
    ``gh issue create`` (that would open a duplicate / collapse the
    credential-isolation job split)."""
    steps = _snapshot_steps()
    idx = _step_index(steps, "Append verdict")
    assert idx >= 0
    run_block = str(steps[idx].get("run", ""))
    assert "gh issue create" not in run_block, (
        "verdict step must append to the existing issue, not create a new one"
    )


def test_snapshot_job_credential_isolation_documented() -> None:
    """AC4 — a header comment must document WHY the job is credential-
    isolated (comments are stripped by safe_load, so assert on raw text,
    in the region above the `snapshot:` job key)."""
    text = WORKFLOW.read_text()
    job_pos = text.find("\n  snapshot:")
    assert job_pos > 0, "snapshot job key not found"
    header = text[:job_pos]
    # The most recent comment block before the job must explain isolation.
    tail = header[-1600:]
    assert "credential" in tail.lower()
    assert "R2" in tail and "isolat" in tail.lower()


def test_snapshot_diff_artifact_lives_outside_snapshots_dir() -> None:
    """Regression (cross-module P0/P1): the diff+verdict artifact must NOT be
    written inside data/manifests/snapshots/. The ingest snapshot-locator globs
    snapshots/<sha>*.json (would promote the diff as latest.json) and
    _rebuild_index globs snapshots/*.json (would pollute the canonical index)."""
    blob = " ".join(str(s.get("run", "")) for s in _snapshot_steps())
    tokens = blob.split()
    diff_out = tokens[tokens.index("--diff-out") + 1].strip('"').strip("'")
    assert "data/manifests/snapshots" not in diff_out, (
        "diff artifact must be a sibling of snapshots/, not inside it"
    )


def test_snapshot_job_has_issues_write_permission() -> None:
    """The verdict-comment step calls `gh issue comment`; the job-level
    permissions block overrides the workflow default, so it must grant
    issues: write or the comment 403s in CI."""
    perms = _load_jobs()["snapshot"].get("permissions", {})
    assert perms.get("issues") == "write", (
        "snapshot job needs issues: write for the gh issue comment step"
    )


def test_verdict_step_uses_rest_list_not_search() -> None:
    """Regression: locate the just-created issue via the immediately-consistent
    REST list (--json), not gh's eventually-consistent --search (which lags
    issue creation by seconds-to-minutes and would silently drop the verdict)."""
    steps = _snapshot_steps()
    run_block = str(steps[_step_index(steps, "Append verdict")].get("run", ""))
    assert "--json" in run_block, "verdict lookup must use the REST list (--json)"
    assert "--search" not in run_block, (
        "verdict lookup must NOT use --search (eventually-consistent index)"
    )


def test_snapshot_generate_step_guards_missing_csv() -> None:
    """The generate step must skip-with-warning, not FileNotFoundError,
    if the poll CSV commit never landed despite status=='changed'."""
    steps = _snapshot_steps()
    run_block = str(steps[_step_index(steps, "Generate snapshot")].get("run", ""))
    assert "! -f" in run_block, "generate step must guard on the CSV file's presence"
    assert "data/raw/csv/${NEW_SHA}.csv" in run_block
    assert "exit 0" in run_block, "missing CSV must be a graceful skip, not a hard error"


def test_verdict_lookup_passes_sha_as_jq_arg_with_limit() -> None:
    """Locate the issue by passing short_sha to jq as
    DATA (--arg), never interpolated into the jq program text, and bound the list."""
    steps = _snapshot_steps()
    run_block = str(steps[_step_index(steps, "Append verdict")].get("run", ""))
    assert "--arg s" in run_block, "short_sha must reach jq via --arg (data, not program)"
    assert "--limit" in run_block, "gh issue list must bound results (default is 30)"


def test_tranche_poll_failure_issue_comments_on_an_existing_open_issue() -> None:
    """A multi-hour upstream outage used to open a NEW tranche-poll-failure
    issue on every 30-minute tick. The step must look for an open one
    first and, when it finds one, comment instead of creating another."""
    steps = _load_steps()
    idx = _step_index(steps, "Open tranche-poll-failure issue")
    assert idx >= 0, "tranche-poll-failure issue step missing"
    run_block = str(steps[idx].get("run", ""))

    list_pos = run_block.find("gh issue list")
    comment_pos = run_block.find("gh issue comment")
    create_pos = run_block.find("gh issue create")
    assert list_pos >= 0, "missing dedup probe ('gh issue list')"
    assert comment_pos >= 0, "missing 'gh issue comment' fallback"
    assert create_pos >= 0, "missing 'gh issue create'"
    assert list_pos < comment_pos < create_pos, (
        "must look up an existing issue, comment on it if found, and only "
        "fall through to create when none is open"
    )
    assert "tranche-poll-failure" in run_block[:list_pos + 200]


def test_tranche_poll_failure_comment_does_not_match_the_tranche_ready_issue() -> None:
    """The ``tranche-poll-failure`` label is shared with the snapshot
    job's \"tranche-ready record refused\" issue (title starts with
    ``[poll]``, pinned in test_poll_pursue_workflow_tranche_ready.py).
    The lookup here must filter by this step's own title prefix so it
    never comments on that unrelated issue instead of opening its own."""
    steps = _load_steps()
    idx = _step_index(steps, "Open tranche-poll-failure issue")
    run_block = str(steps[idx].get("run", ""))
    assert "startswith(\"PURSUE poll\")" in run_block or "startswith('PURSUE poll')" in run_block


def test_tranche_poll_failure_comment_carries_time_and_error_class() -> None:
    """The comment on an existing issue must carry the new run's time
    and error class, per the task spec, not just a bare "still failing"."""
    steps = _load_steps()
    idx = _step_index(steps, "Open tranche-poll-failure issue")
    step = steps[idx]
    run_block = str(step.get("run", ""))
    env = step.get("env", {})
    assert "ERROR_CLASS" in env and "extra_exception_type" in str(env["ERROR_CLASS"])
    comment_line_start = run_block.find("gh issue comment")
    comment_snippet = run_block[comment_line_start:comment_line_start + 300]
    assert "ERROR_CLASS" in comment_snippet
    # The body must actually carry the run's timestamp and run URL (not just
    # name variables that are defined elsewhere).
    assert "${now}" in comment_snippet, comment_snippet
    assert "${RUN_URL}" in comment_snippet, comment_snippet
    assert 'now=$(date -u +%Y-%m-%dT%H:%M:%SZ)' in run_block
    assert "RUN_URL" in env and "github.run_id" in str(env["RUN_URL"])


def _close_step(label: str) -> dict:
    steps = _load_steps()
    found = [
        s for s in steps
        if "gh issue close" in str(s.get("run", "")) and label in str(s.get("run", ""))
    ]
    assert len(found) == 1, f"want exactly one close step for {label}, got {len(found)}"
    return found[0]


def test_outage_issue_closes_when_the_poll_recovers() -> None:
    """A stale open tranche-poll-failure issue used to absorb later, unrelated
    outages as comments. A healthy poll run must close every open one."""
    steps = _load_steps()
    step = _close_step("tranche-poll-failure")
    cond = " ".join(str(step.get("if", "")).split())
    assert "steps.poll.outcome == 'success'" in cond, cond
    assert "steps.poll.outputs.status != 'failed'" in cond or "status != 'failed'" in cond, cond
    assert "failure" not in cond, cond
    run = str(step["run"])
    assert "--label tranche-poll-failure" in run and "--state open" in run
    assert "--limit" in run, "gh issue list must bound results"
    assert "gh issue close" in run and "--comment" in run
    assert "RUN_URL" in run and "github.run_id" in str(step["env"]["RUN_URL"])
    assert "secrets.GITHUB_TOKEN" in str(step["env"]["GH_TOKEN"])
    # Only after the open-issue step, so a failing run never closes its own issue.
    assert steps.index(step) > _step_index(steps, "Open tranche-poll-failure issue")


def test_outage_close_step_spares_the_tranche_ready_issue() -> None:
    """The label is shared with the snapshot job's "[poll] tranche-ready record
    refused" issue; only this lane's own "PURSUE poll ..." issues may be closed."""
    run = str(_close_step("tranche-poll-failure")["run"])
    assert 'startswith("PURSUE poll")' in run or "startswith('PURSUE poll')" in run


def test_pdf_health_issue_closes_when_the_pdf_lane_recovers() -> None:
    step = _close_step("pdf-health-failure")
    cond = " ".join(str(step.get("if", "")).split())
    assert "steps.pdf_health.outcome == 'success'" in cond, cond
    run = str(step["run"])
    assert "--label pdf-health-failure" in run and "--state open" in run
    assert "--comment" in run and "RUN_URL" in run
