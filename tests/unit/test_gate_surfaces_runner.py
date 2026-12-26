"""Every surface runs its checks through ``scripts/run_gates.py``, and nothing else.

The guarantees the meta-test keeps now that the surfaces call the runner:

* every check a surface runs is a registry row: ``ship-ready`` and
  ``release-gate`` run only the runner, which runs only registry rows;
* no surface runs a check command directly: ``ship-ready``'s one prerequisite
  is the ``ship-env`` interpreter guard, and every other ``release-gate`` step
  is declared setup that runs no check;
* a row's ``cmd`` is what runs: the runner executes it as written, so nothing
  is bound to a row by name only.

The first tests feed fixtures to the parsers; the rest run on the repo.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from pursue_index.gates.registry import Registry, load_registry
from tests.support import gate_audit as audit
from tests.support import gate_surfaces as surfaces

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "release-gate.yml"

_REG = """\
version: 1
checks:
  - id: ship-env
    cmd: make ship-env
    class: block
    harm: wrong
    reason: r
    reads: [interpreter]
    decision: D-100-E7 row 4
    surfaces: {ship-ready: ship-env}
  - id: llms
    cmd: python scripts/build_llms_txt.py --check
    class: block
    harm: wrong
    reason: r
    reads: [manifest]
    decision: D-100-E7 row 16
    surfaces: {release-gate: 4b}
setup:
  - {surface: release-gate, entry: Check out, reason: checkout}
  - {surface: release-gate, entry: Install Python test deps, reason: deps}
  - {surface: release-gate, entry: Install web deps, reason: deps}
  - {surface: release-gate, entry: Install worker deps (npm ci), reason: deps}
"""

_WF = """\
jobs:
  release-gate:
    steps:
      - name: Check out
        uses: actions/checkout@abc
      - name: Install Python test deps
        run: pip install -e . pytest
      - name: Gates — block (pre-install)
        run: python scripts/run_gates.py --surface release-gate --class block --phase pre-install
      - name: Install web deps
        run: npm ci --ignore-scripts
      - name: Install worker deps (npm ci)
        run: npm ci
      - name: Gates — block
        run: python scripts/run_gates.py --surface release-gate --class block --phase post-install
      - name: Gates — warn
        continue-on-error: true
        run: python scripts/run_gates.py --surface release-gate --class warn
"""

_MK = ("ship-ready: ship-env\n"
       "\t+@$(PYTHON) scripts/run_gates.py --surface ship-ready --class all\n"
       "\t@echo done\n")


@pytest.fixture
def fx(tmp_path: Path) -> dict[str, Path]:
    out = {}
    for key, name, text in (("reg", "checks.yaml", _REG), ("wf", "rg.yml", _WF),
                            ("mk", "Makefile", _MK)):
        out[key] = tmp_path / name
        out[key].write_text(text, encoding="utf-8")
    return out


def _wf_problems(fx: dict[str, Path]) -> list[str]:
    reg = load_registry(fx["reg"])
    return audit.release_gate_problems(reg, surfaces.release_gate_steps(fx["wf"]))


def _mk_problems(fx: dict[str, Path]) -> list[str]:
    reg = load_registry(fx["reg"])
    return audit.ship_ready_problems(reg, *surfaces.make_target(fx["mk"], "ship-ready"))


def test_the_fixture_surfaces_pass(fx: dict[str, Path]) -> None:
    assert _wf_problems(fx) == []
    assert _mk_problems(fx) == []


def test_a_step_that_runs_a_check_outside_the_runner_is_named(fx: dict[str, Path]) -> None:
    fx["wf"].write_text(_WF + "      - name: 4b — llms\n"
                        "        run: python scripts/build_llms_txt.py --check\n")
    assert _wf_problems(fx) == [
        "release-gate step '4b' is neither a runner step nor declared setup"]
    fx["wf"].write_text(_WF.replace("pip install -e . pytest",
                                    "pip install -e . pytest && pytest tests/x.py"))
    assert _wf_problems(fx) == [
        "release-gate setup step 'Install Python test deps' runs a check: "
        "pip install -e . pytest && pytest tests/x.py"]


def test_the_warn_step_alone_continues_on_error(fx: dict[str, Path]) -> None:
    fx["wf"].write_text(_WF.replace("      - name: Gates — warn\n        continue-on-error: true\n",
                                    "      - name: Gates — warn\n"))
    assert _wf_problems(fx) == ["release-gate warn step must set continue-on-error: true"]
    for name in ("Gates — block (pre-install)", "Gates — block"):
        text = _WF.replace(f"      - name: {name}\n",
                           f"      - name: {name}\n        continue-on-error: true\n")
        fx["wf"].write_text(text)
        assert _wf_problems(fx) == ["release-gate block step must not continue on error"]


def test_the_pre_install_block_step_comes_before_both_installs(fx: dict[str, Path]) -> None:
    pre = ("      - name: Gates — block (pre-install)\n"
           "        run: python scripts/run_gates.py --surface release-gate --class block "
           "--phase pre-install\n")
    moved = _WF.replace(pre, "").replace("      - name: Install worker deps", pre +
                                         "      - name: Install worker deps")
    fx["wf"].write_text(moved)
    assert _wf_problems(fx) == [
        "release-gate pre-install block step must come before every npm ci step"]
    fx["wf"].write_text(_WF.replace(pre, pre + "        if: always()\n"))
    assert _wf_problems(fx) == ["release-gate pre-install block step must not have an if:"]


def test_two_block_calls_for_one_phase_are_named(fx: dict[str, Path]) -> None:
    fx["wf"].write_text(_WF.replace("--class block --phase post-install",
                                    "--class block --phase pre-install"))
    assert _wf_problems(fx) == [
        "release-gate must call the runner for block (pre-install), then block "
        "(post-install), then warn: got [('release-gate', 'block', 'pre-install'), "
        "('release-gate', 'block', 'pre-install'), ('release-gate', 'warn', None)]"]


def test_a_ship_ready_prerequisite_besides_the_guard_is_named(fx: dict[str, Path]) -> None:
    fx["mk"].write_text(_MK.replace("ship-ready: ship-env", "ship-ready: ship-env new-gate"))
    assert _mk_problems(fx) == ["ship-ready runs 'new-gate' outside the runner"]
    fx["mk"].write_text(_MK + "\t$(PYTHON) scripts/build_llms_txt.py --check\n")
    assert _mk_problems(fx) == [
        "ship-ready recipe runs a check outside the runner: "
        "$(PYTHON) scripts/build_llms_txt.py --check"]


def test_step_parsing_refuses_an_unnamed_step_and_takes_any_dash(tmp_path: Path) -> None:
    wf = tmp_path / "w.yml"
    wf.write_text("jobs:\n  j:\n    steps:\n      - uses: actions/checkout@abc\n")
    with pytest.raises(ValueError, match="has no name"):
        surfaces.release_gate_steps(wf)
    wf.write_text("jobs:\n  j:\n    steps:\n"
                  "      - {name: 4b \u2014 a, run: x}\n      - {name: 4c \u2013 b, run: x}\n"
                  "      - {name: 4d - c, run: x}\n      - {name: Install deps, run: x}\n")
    assert [s.label for s in surfaces.release_gate_steps(wf)] == [
        "4b", "4c", "4d", "Install deps"]


def test_make_target_reads_a_recipe_under_prerequisites(tmp_path: Path) -> None:
    mk = tmp_path / "Makefile"
    mk.write_text("x: a\nx:\n\t@echo one\n\n# c\ny: z\n\techo two\n")
    assert surfaces.make_target(mk, "y") == (["z"], ["echo two"])
    assert surfaces.make_target(mk, "x") == (["a"], ["@echo one"])


# ---- the repo itself --------------------------------------------------------


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry(ROOT / "gates" / "checks.yaml")


def test_ship_ready_runs_only_the_guard_then_the_runner(registry: Registry) -> None:
    prereqs, recipe = surfaces.make_target(ROOT / "Makefile", "ship-ready")
    assert prereqs == ["ship-env"]
    assert audit.ship_ready_problems(registry, prereqs, recipe) == []


def test_release_gate_is_two_block_steps_and_one_warn_step(registry: Registry) -> None:
    steps = surfaces.release_gate_steps(WORKFLOW)
    assert audit.release_gate_problems(registry, steps) == []
    calls = [c for s in steps for c in surfaces.runner_phased_calls(s.run)]
    assert calls == [("release-gate", "block", "pre-install"),
                     ("release-gate", "block", "post-install"), ("release-gate", "warn", None)]


def test_the_pre_install_block_step_stops_the_job_before_npm_ci() -> None:
    steps = surfaces.release_gate_steps(WORKFLOW)
    pre = [i for i, s in enumerate(steps)
           if "--class block --phase pre-install" in s.run]
    installs = [i for i, s in enumerate(steps) if "npm ci" in s.run]
    assert len(pre) == 1 and len(installs) == 2
    assert pre[0] < min(installs)
    assert not steps[pre[0]].continue_on_error
    raw = yaml.safe_load(WORKFLOW.read_text())["jobs"]["release-gate"]["steps"]
    assert "if" not in raw[pre[0]]
    assert "continue-on-error" not in raw[pre[0]]


def test_every_block_step_running_a_workflow_tests_row_sets_the_gate_env(
        registry: Registry) -> None:
    raw = yaml.safe_load(WORKFLOW.read_text())["jobs"]["release-gate"]["steps"]
    names = {"GATE_EVENT", "GATE_BASE_SHA", "GATE_HEAD_SHA"}
    checked = []
    for step in raw:
        run = step.get("run", "")
        if "run_gates.py" not in run or "--class block" not in run:
            continue
        # Every row that runs workflow_tests_gate.py is a pre-install row today, but the
        # env is required of both block steps so a row moved between phases stays covered.
        assert any("workflow_tests_gate.py" in r.cmd for r in registry.rows)
        checked.append(step["name"])
        assert names <= set(step.get("env") or {}), step["name"]
    assert len(checked) == 2


def test_no_pre_install_row_needs_node_modules(registry: Registry) -> None:
    pre = [r for r in registry.rows if r.phase == "pre-install"]
    assert pre
    by_id = {r.id: r for r in registry.rows}
    for r in pre:
        assert not re.search(r"\bnpm\b|\bnpx\b|\bnode\b", r.cmd), r.id
        assert "release-gate" in r.surfaces and r.cls in ("block", "warn"), r.id
        for dep in r.after:
            assert dep != "astro-build" and by_id[dep].phase == "pre-install", (r.id, dep)


def test_release_gate_job_keeps_its_name() -> None:
    import yaml

    assert "release-gate" in yaml.safe_load(WORKFLOW.read_text())["jobs"]


def test_release_gate_triggers_on_the_registry_and_the_runner() -> None:
    import fnmatch

    import yaml

    doc = yaml.safe_load(WORKFLOW.read_text())
    paths = (doc.get("on") or doc[True])["pull_request"]["paths"]
    for f in ("gates/checks.yaml", "scripts/run_gates.py", "scripts/_gate_plan.py",
              "scripts/_gate_record.py", "src/pursue_index/gates/registry.py"):
        assert any(fnmatch.fnmatchcase(f, p) for p in paths), f
