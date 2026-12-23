"""The autopilot's check steps run through ``scripts/run_gates.py``.

``storage-verify`` and ``ship-ready`` are each one runner call,
``--surface autopilot --class all --entry <step> --json <record>``. A failing
``warn`` row lets the tick go on and lands in the result's ``warnings``; a
failing ``block`` row stops the tick, naming the row. ``web-tests`` runs no
command: its rows are the release gate's 5c/5d web rows, which the ship-ready
call already runs, so they run once. Only the storage-verify call gets the
storage credentials.
"""

from __future__ import annotations

import re
from pathlib import Path

from pursue_index.tranche_autopilot import ExitCode
from pursue_index.tranche_autopilot.child_env import STORAGE_KEYS
from pursue_index.tranche_autopilot.runner import CommandResult
from tests.support.autopilot_fakes import (
    FakeRunner,
    make_checkout,
    make_ship_python,
    receipt,
    run_engine,
    steps_by_name,
)
from tests.support.autopilot_gate_fakes import gate_entry, gate_record, gate_row

# A credential-shaped variable name; the test reads names only, never values.
_CREDENTIAL_NAME = re.compile(r"(^|_)R2_|SECRET|ACCESS_KEY|ACCOUNT_ID|TOKEN|PASSWORD")


def _gate_calls(runner: FakeRunner) -> list[list[str]]:
    return [c for c in runner.calls if gate_entry(c) is not None]


def test_each_check_step_is_one_runner_call_for_its_entry(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    code, doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.DONE
    calls = _gate_calls(runner)
    assert [gate_entry(c) for c in calls] == ["storage-verify", "ship-ready"]
    python = {"storage-verify": "python", "ship-ready": str(make_ship_python(tmp_path))}
    for call in calls:
        assert call[:7] == [python[call[7]], "scripts/run_gates.py", "--surface", "autopilot",
                            "--class", "all", "--entry"]
        assert call[8] == "--json" and not Path(call[9]).is_relative_to(repo)
    assert not any(c[0] in ("make", "npm") for c in runner.calls)
    assert ["pursue", "storage", "verify"] not in runner.calls
    steps = steps_by_name(doc)
    assert steps["web-tests"]["status"] == "skipped"
    assert "ship-ready" in steps["web-tests"]["detail"]
    assert doc["warnings"] == []


def test_a_failing_warn_row_completes_and_is_recorded(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.gates["ship-ready"] = gate_record(0, [
        gate_row("stamp"),
        gate_row("arch-check", "warn", "warn", tail=["arch: notice on x.py"]),
    ])
    code, doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.DONE
    assert doc["warnings"] == [{"step": "ship-ready", "row": "arch-check", "status": "warn",
                                "detail": "arch: notice on x.py"}]
    assert steps_by_name(doc)["ship-ready"]["status"] == "ok"


def test_a_shared_warn_row_that_printed_warn_is_recorded(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.gates["storage-verify"] = gate_record(0, [
        gate_row("storage-verify"),
        gate_row("storage-verify-backup-tier", "shared", "warn",
                 warn_lines=["WARN: backup tier credentials missing"]),
    ])
    code, doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.DONE
    assert doc["warnings"] == [{"step": "storage-verify", "row": "storage-verify-backup-tier",
                                "status": "shared",
                                "detail": "WARN: backup tier credentials missing"}]


def test_a_failing_block_row_stops_the_tick_naming_the_row(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.gates["ship-ready"] = gate_record(1, [
        gate_row("arch-check", "warn", "warn"), gate_row("stamp", "fail"),
        gate_row("python-suite", "not run")], out="FAIL: stamp: ...")
    code, doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.GATE_FAILED
    assert doc["failed_step"] == "ship-ready"
    assert "block row stamp failed" in doc["message"]
    assert "stamp" in steps_by_name(doc)["ship-ready"]["detail"]
    assert steps_by_name(doc)["ship-ready"]["exit_code"] == 1
    assert [w["row"] for w in doc["warnings"]] == ["arch-check"]
    assert doc["promote_commits"] == []
    assert steps_by_name(doc)["commit"]["status"] == "not-run"


def test_a_runner_that_leaves_no_record_fails_closed(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.gates["storage-verify"] = gate_record(0, write=False)
    code, doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.GATE_FAILED
    assert doc["failed_step"] == "storage-verify"
    assert "no result record" in doc["message"]


def test_a_runner_that_could_not_plan_fails_the_step(tmp_path: Path) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    runner.gates["ship-ready"] = lambda a, c: CommandResult(2, "", "run_gates: bad registry")
    code, doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.GATE_FAILED
    assert doc["failed_step"] == "ship-ready"
    assert "exit 2" in doc["message"]


def test_only_the_storage_verify_call_sees_a_storage_credential(tmp_path: Path) -> None:
    from pursue_index.tranche_autopilot import AutopilotConfig, run_autopilot

    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    (tmp_path / "root").mkdir()
    creds = {name: "placeholder" for name in STORAGE_KEYS}
    # The credentials sit in the base env too: the scoping must not rely on
    # the caller having kept them out of it.
    run_autopilot(AutopilotConfig(
        "ab" * 32, tmp_path / "out.json", repo, runner,
        {"PURSUE_DATA_ROOT": str(tmp_path / "root"), "PATH": "/usr/bin", **creds},
        lambda _r: 0, storage_env=creds, ship_python=make_ship_python(tmp_path)))
    seen = 0
    for argv, env in zip(runner.calls, runner.envs, strict=True):
        names = set(env or {})
        credential_names = {n for n in names if _CREDENTIAL_NAME.search(n)}
        if gate_entry(argv) == "storage-verify":
            seen += 1
            assert set(STORAGE_KEYS) <= names
        else:
            assert credential_names == set(), (argv[:3], sorted(credential_names))
    assert seen == 1
