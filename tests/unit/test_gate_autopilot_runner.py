"""Meta-test: the autopilot runs its checks through the runner, each row once.

The autopilot's check steps call ``scripts/run_gates.py --surface autopilot
--entry <step>``. Here, on the real registry:

* the ship-ready entry selects exactly the rows ``make ship-ready`` runs,
  in the same order;
* every autopilot row the runner can run is bound to exactly one entry, so
  no row runs in two calls;
* one web test set: the autopilot, ``ship-ready`` and the release gate run
  the same ``npm run test:*`` rows;
* a fixture tick issues no check command except through the runner: every
  other command is a state change (``pursue ingest ...``) or the dry run, the
  one row whose command carries the tranche (``<sha>``) and so is run by the
  step itself. Every entry with runnable rows is called once.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pursue_index.gates.registry import Registry, load_registry
from pursue_index.tranche_autopilot import ExitCode
from pursue_index.tranche_autopilot.steps import STEP_NAMES
from tests.support.autopilot_fakes import (
    SHA,
    FakeRunner,
    is_probe,
    make_checkout,
    receipt,
    run_engine,
)
from tests.support.autopilot_gate_fakes import gate_entry
from tests.support.gate_audit import runs_a_check
from tests.support.gate_runner import plan_module

ROOT = Path(__file__).resolve().parents[2]
gp = plan_module()
_PLACEHOLDER = re.compile(r"<[\w-]+>")
_WEB = re.compile(r"npm run test:")


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry(ROOT / "gates" / "checks.yaml")


def _runnable(cmd: str) -> bool:
    return not (cmd.startswith("(in-process)") or _PLACEHOLDER.search(cmd))


def _runner_entries(registry: Registry) -> list[str]:
    """Autopilot entries with a row the runner can run, in step order."""
    bound = {e for r in registry.rows if _runnable(r.cmd)
             for e in r.surfaces.get("autopilot", ())}
    return [s for s in STEP_NAMES if s in bound]


def _ids(registry: Registry, surface: str, entry: str | None = None) -> list[str]:
    return [r.id for g in gp.plan(registry, surface, "all", entry=entry) for r in g.rows]


def test_the_runner_entries_are_storage_verify_and_ship_ready(registry: Registry) -> None:
    assert _runner_entries(registry) == ["storage-verify", "ship-ready"]


def test_autopilot_ship_ready_runs_the_make_ship_ready_rows(registry: Registry) -> None:
    assert _ids(registry, "autopilot", "ship-ready") == _ids(registry, "ship-ready")


def test_every_runnable_autopilot_row_runs_in_one_call(registry: Registry) -> None:
    entries = set(_runner_entries(registry))
    for row in registry.rows:
        calls = [e for e in row.surfaces.get("autopilot", ()) if e in entries]
        if _runnable(row.cmd) and "autopilot" in row.surfaces:
            assert len(calls) == 1, (row.id, calls)


def test_one_web_test_set_on_every_surface(registry: Registry) -> None:
    def web(surface: str) -> set[str]:
        return {r.id for r in registry.rows if surface in r.surfaces and _WEB.search(r.cmd)}

    assert web("autopilot") == web("ship-ready") == web("release-gate")
    assert web("autopilot")  # not trivially equal
    assert not any(r.surfaces.get("autopilot") == ("web-tests",) for r in registry.rows)
    assert "web-tests" in {s.entry for s in registry.setup if s.surface == "autopilot"}


def test_the_autopilot_runs_no_check_except_through_the_runner(
        tmp_path: Path, registry: Registry) -> None:
    repo = make_checkout(tmp_path, receipt())
    runner = FakeRunner(repo)
    code, _doc = run_engine(tmp_path, repo, runner)
    assert code == ExitCode.DONE
    by_surface = {r.cmd.replace("<sha>", SHA) for r in registry.rows
                  if "autopilot" in r.surfaces and not _runnable(r.cmd)}
    called = []
    for argv in runner.calls:
        if argv[0] == "git" or is_probe(argv):  # the probe is a precondition, not a check
            continue
        entry = gate_entry(argv)
        if entry is not None:
            called.append(entry)
            continue
        command = " ".join(argv)
        assert argv[:2] == ["pursue", "ingest"], command
        assert not runs_a_check(registry, command) or command in by_surface, command
    assert called == _runner_entries(registry)
