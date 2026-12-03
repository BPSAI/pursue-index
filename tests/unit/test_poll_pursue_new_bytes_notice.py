"""The poll workflow's last job prints a notice when published bytes changed.

Structure pins on ``.github/workflows/poll-pursue.yml``:

* step ``r2_archive`` passes ``--drift-out "$RUNNER_TEMP/new-bytes.txt"`` and the
  next step exposes the validated lines as the ``poll`` job output ``new_bytes``;
* job ``new-bytes-notice`` is the last job, nothing depends on it, it runs with
  ``always()`` after ``poll``, ``snapshot`` and ``promote``, has no checkout, no
  ``gh``/``git`` and no write permissions, and says in its name that it is a
  notice, not a pipeline failure;
* apart from that argument, that step and that output, job ``poll`` is the same
  as on ``origin/main``, and no step of ``poll``, ``snapshot`` or ``promote``
  reads ``new_bytes`` or the file.
"""

from __future__ import annotations

import copy
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_REL = ".github/workflows/poll-pursue.yml"
NOTICE_JOB = "new-bytes-notice"
DRIFT_ARG = ' --drift-out "$RUNNER_TEMP/new-bytes.txt"'
EXPOSE_ID = "new_bytes"
LINE_RE = "^[0-9a-f]{16} [0-9a-f]{64} [0-9a-f]{64}$"
CID, OLD, NEW = "0123456789abcdef", "a" * 64, "b" * 64


def _jobs(text: str) -> dict:
    return yaml.safe_load(text)["jobs"]


@pytest.fixture(scope="module")
def jobs() -> dict:
    return _jobs((REPO_ROOT / WORKFLOW_REL).read_text())


def _main_jobs() -> dict:
    try:
        text = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", f"origin/main:{WORKFLOW_REL}"],
            check=True, capture_output=True, text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("origin/main is not available in this checkout")
    jobs = _jobs(text)
    if "new-bytes-notice" in jobs:
        # Once the notice is on main, this comparison has done its job (it pins the
        # change that added the notice). Skipping then keeps it from failing every
        # later pull request that changes job ``poll`` for an unrelated reason; the
        # isolation tests below keep holding on every change.
        pytest.skip("the notice is already on origin/main")
    return jobs


def _without_notice_parts(poll: dict) -> dict:
    """Job ``poll`` with the drift-out argument, the exposing step and its output removed."""
    poll = copy.deepcopy(poll)
    poll.get("outputs", {}).pop("new_bytes", None)
    steps = [s for s in poll["steps"] if s.get("id") != EXPOSE_ID]
    for step in steps:
        if step.get("id") == "r2_archive":
            step["run"] = step["run"].replace(DRIFT_ARG, "")
    poll["steps"] = steps
    return poll


def _step(jobs: dict, job: str, step_id: str) -> dict:
    found = [s for s in jobs[job]["steps"] if s.get("id") == step_id]
    assert len(found) == 1, f"job {job} has {len(found)} steps with id {step_id}"
    return found[0]


def _notice(jobs: dict) -> dict:
    assert NOTICE_JOB in jobs, f"no job {NOTICE_JOB}"
    return jobs[NOTICE_JOB]


def _run_bash(script: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", script],
        capture_output=True, text=True, env={"PATH": os.environ["PATH"], **env},
    )


def test_the_archive_step_writes_the_drift_file(jobs):
    run = _step(jobs, "poll", "r2_archive")["run"]
    assert DRIFT_ARG.strip() in run


def test_the_next_step_exposes_the_lines_as_a_job_output(jobs):
    steps = jobs["poll"]["steps"]
    ids = [s.get("id") for s in steps]
    assert EXPOSE_ID in ids
    assert ids.index(EXPOSE_ID) == ids.index("r2_archive") + 1
    expose = steps[ids.index(EXPOSE_ID)]
    assert expose.get("continue-on-error") is True
    assert LINE_RE in expose["run"]
    assert f"steps.{EXPOSE_ID}.outputs." in jobs["poll"]["outputs"]["new_bytes"]


def _expose(jobs: dict, content: str | None) -> tuple[subprocess.CompletedProcess, str]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "github_output"
        out.write_text("")
        if content is not None:
            (Path(tmp) / "new-bytes.txt").write_text(content)
        done = _run_bash(
            _step(jobs, "poll", EXPOSE_ID)["run"],
            {"RUNNER_TEMP": tmp, "GITHUB_OUTPUT": str(out)},
        )
        return done, out.read_text()


def _output_value(text: str, name: str) -> str:
    match = re.search(rf"^{name}<<(\S+)\n(.*?)^\1$", text, re.M | re.S)
    return match.group(2) if match else ""


DELIMITER_RE = re.compile(r"NEW_BYTES_[0-9a-f]{32}")


def _delimiter(text: str, name: str) -> str:
    match = re.search(rf"^{name}<<(\S+)$", text, re.M)
    return match.group(1) if match else ""


def test_the_exposing_step_keeps_only_well_formed_lines(jobs):
    good = f"{CID} {OLD} {NEW}"
    done, written = _expose(jobs, f"{good}\n::error::x {OLD} {NEW}\nnot hex\n{CID} {OLD}\n")
    assert done.returncode == 0, done.stderr
    assert _output_value(written, "triples") == f"{good}\n"
    assert "::error::" not in done.stdout + done.stderr + written
    assert DELIMITER_RE.fullmatch(_delimiter(written, "triples")), written


@pytest.mark.parametrize("delimiter", ["EOF", "NEW_BYTES_", "NEW_BYTES_" + "a" * 31,
                                       "NEW_BYTES_" + "a" * 33, "NEW_BYTES_" + "A" * 32,
                                       "NEW_BYTES_" + "g" * 32])
def test_the_delimiter_check_rejects_a_fixed_or_malformed_delimiter(delimiter):
    written = f"triples<<{delimiter}\nline\n{delimiter}\n"
    assert not DELIMITER_RE.fullmatch(_delimiter(written, "triples"))


def test_the_delimiter_check_accepts_a_random_delimiter():
    written = "triples<<NEW_BYTES_" + "0123456789abcdef" * 2 + "\nline\n"
    assert DELIMITER_RE.fullmatch(_delimiter(written, "triples"))


@pytest.mark.parametrize("content", [None, "", "junk only\n"])
def test_no_valid_lines_sets_no_output(jobs, content):
    done, written = _expose(jobs, content)
    assert done.returncode == 0, done.stderr
    assert "triples" not in written


def test_the_notice_job_is_last_and_nothing_depends_on_it(jobs):
    assert list(jobs)[-1] == NOTICE_JOB
    for name, job in jobs.items():
        needs = job.get("needs", [])
        needs = [needs] if isinstance(needs, str) else needs
        assert NOTICE_JOB not in needs, name


def test_the_notice_job_runs_always_after_poll_snapshot_and_promote(jobs):
    job = _notice(jobs)
    assert {"poll", "snapshot", "promote"} <= set(job["needs"])
    assert "always()" in job["if"]
    assert "needs.poll.outputs.new_bytes != ''" in job["if"]


def test_the_notice_job_has_no_checkout_tools_or_write_permissions(jobs):
    job = _notice(jobs)
    perms = job.get("permissions")
    assert perms == {} or perms == "read-all" or (
        isinstance(perms, dict) and set(perms.values()) <= {"read", "none"}
    )
    for step in job["steps"]:
        assert "uses" not in step
        assert not re.search(r"\b(gh|git)\b", step.get("run", ""))
        assert not any("TOKEN" in k for k in step.get("env", {}))


_INTERPOLATION = "${{"


def test_the_notice_job_run_bodies_hold_no_expression_interpolation(jobs):
    for step in _notice(jobs)["steps"]:
        assert _INTERPOLATION not in step["run"], step["run"]
        assert "NEW_BYTES" in step.get("env", {}), "values come through env"


@pytest.mark.parametrize("run", [
    'echo "${{ needs.poll.outputs.new_bytes }}"',
    "printf '%s' ${{needs.poll.outputs.new_bytes}}",
])
def test_the_interpolation_check_catches_an_expression_in_a_run_body(run):
    broken = {"steps": [{"run": run, "env": {"NEW_BYTES": "x"}}]}
    with pytest.raises(AssertionError):
        test_the_notice_job_run_bodies_hold_no_expression_interpolation({NOTICE_JOB: broken})


def test_the_notice_job_name_says_notice_not_a_pipeline_failure(jobs):
    name = _notice(jobs).get("name", "")
    assert "NOTICE" in name and "not a pipeline failure" in name


def test_the_notice_job_prints_one_line_per_triple_then_fails(jobs):
    steps = _notice(jobs)["steps"]
    assert len(steps) == 1
    step = steps[0]
    second = f"{'f' * 16} {NEW} {OLD}"
    done = _run_bash(step["run"], {"NEW_BYTES": f"{CID} {OLD} {NEW}\n{second}\n"})
    assert done.returncode == 1
    lines = [ln for ln in done.stdout.splitlines() if ln.startswith("NOTICE published")]
    assert lines == [
        f"NOTICE published bytes changed: card {CID} previous {OLD} new {NEW}",
        f"NOTICE published bytes changed: card {'f' * 16} previous {NEW} new {OLD}",
    ]
    assert "not a pipeline failure" in done.stdout


def test_poll_is_unchanged_apart_from_the_drift_file_and_its_output(jobs):
    assert _without_notice_parts(jobs["poll"]) == _without_notice_parts(_main_jobs()["poll"])


@pytest.mark.parametrize("job", ["poll", "snapshot", "promote"])
def test_no_earlier_job_reads_the_new_bytes(jobs, job):
    body = jobs[job] if job != "poll" else _without_notice_parts(jobs["poll"])
    text = yaml.safe_dump(body)
    assert "new_bytes" not in text and "new-bytes.txt" not in text
