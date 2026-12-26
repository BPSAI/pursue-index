"""Every autopilot step starts only the commands its registry binding declares.

Steps (``STEP_NAMES``) are bound to ``gates/checks.yaml`` by name: a check row
whose ``surfaces`` has ``autopilot: <step>``, or a ``setup:`` entry for the
``autopilot`` surface. Each step function is run on its own against a
recording fake runner, down its path that starts commands, and what it
started is held to its binding. A step cannot keep its name and change what it
runs unseen. The cases (each step falls in exactly one):

* runner row: the step starts only ``run_gates.py ... --entry <step>``;
* placeholder row: only that row's cmd, each ``<name>`` one argv token;
* ``(in-process)`` row: nothing, except freshness-recheck, which fetches;
* ``setup:`` entry with no ``cmd``: nothing;
* ``setup:`` entry with ``cmd``: only commands matching one of its templates
  (a final ``<paths>`` matches one or more tokens).
"""

from __future__ import annotations

import dataclasses
import re
import shlex
from pathlib import Path

import pytest

from pursue_index.gates.registry import Registry, load_registry
from pursue_index.tranche_autopilot import steps as rs
from pursue_index.tranche_autopilot.eligibility import Eligibility
from pursue_index.tranche_autopilot.gates import gate_argv
from pursue_index.tranche_autopilot.result import Step
from pursue_index.tranche_autopilot.steps import STEP_NAMES, Context
from tests.support.autopilot_fakes import SHA, FakeRunner, make_checkout, receipt
from tests.support.autopilot_ship_fakes import make_ship_python

ROOT = Path(__file__).resolve().parents[2]
_PLACEHOLDER = re.compile(r"<[\w-]+>")

# The git commands freshness-recheck may start: those of
# fetch_target.fetch_target_problem (the `git config` reads), gitops.origin_url,
# and isolated_fetch.fetch_main (locate the git dir, read the tips, fetch, move
# the ref). The fetch and update-ref carry fixed leading `-c key=value`
# options, dropped before matching.
FRESHNESS_GIT_COMMANDS = (
    "git remote get-url origin",
    "git config --show-scope --includes --get-regexp <pattern>",
    "git rev-parse --git-common-dir",
    "git rev-parse --verify --quiet <ref>",
    "git fetch --quiet <url> <refspec>",
    "git update-ref <ref> <sha>",
)


@pytest.fixture(scope="module")
def registry() -> Registry:
    return load_registry(ROOT / "gates" / "checks.yaml")


def _tokens_match(want: list[str], argv: list[str]) -> bool:
    return len(want) == len(argv) and all(
        _PLACEHOLDER.fullmatch(w) or w == a for w, a in zip(want, argv, strict=True))


def matches(template: str, argv: list[str]) -> bool:
    """``argv`` is the template: each ``<name>`` is one token; a final
    ``<paths>`` is one or more."""
    want = shlex.split(template)
    if want and want[-1] == "<paths>":
        return len(argv) > len(want) - 1 and _tokens_match(want[:-1], argv[:len(want) - 1])
    return _tokens_match(want, argv)


def _without_git_options(argv: list[str]) -> list[str]:
    rest = argv[1:] if argv[:1] == ["git"] else argv
    while rest[:1] == ["-c"]:
        rest = rest[2:]
    return [*argv[:1], *rest] if argv[:1] == ["git"] else argv


def _bindings(step: str, registry: Registry) -> dict[str, list]:
    """The step's bindings, grouped by case. Exactly one case should be set."""
    rows = [r for r in registry.rows if step in r.surfaces.get("autopilot", ())]
    cases: dict[str, list] = {}
    for r in rows:
        if r.cmd.startswith("(in-process)"):
            case = "in-process-fetch" if "fetch origin main" in r.cmd else "in-process"
        elif _PLACEHOLDER.search(r.cmd):
            case = "placeholder"
        else:
            case = "runner"
        cases.setdefault(case, []).append(r)
    for e in registry.setup:
        if e.surface == "autopilot" and e.entry == step:
            cases.setdefault("setup-cmd" if e.cmd else "setup", []).append(e)
    return cases


def case_of(step: str, registry: Registry) -> str:
    cases = _bindings(step, registry)
    assert len(cases) == 1, f"step {step}: expected exactly one binding case, got {sorted(cases)}"
    return next(iter(cases))


def binding_problems(step: str, registry: Registry, calls: list[list[str]]) -> list[str]:
    """Each started command the step's binding does not declare, naming the step."""
    case, items = next(iter(_bindings(step, registry).items()))
    templates: list[str] = []
    if case == "placeholder":
        templates = [r.cmd for r in items]
    elif case == "setup-cmd":
        templates = list(items[0].cmd)
    elif case == "in-process-fetch":
        templates = list(FRESHNESS_GIT_COMMANDS)
    declared = {"runner": f"run_gates.py --surface autopilot --entry {step}"}.get(
        case, " | ".join(templates) or "nothing")

    def ok(argv: list[str]) -> bool:
        if case == "runner":
            return argv == gate_argv(step, Path(argv[-1]), argv[0])
        seen = _without_git_options(argv) if case == "in-process-fetch" else argv
        return any(matches(t, seen) for t in templates)

    out = [f"step {step} started {shlex.join(a)!r}, not declared by its binding ({case}: "
           f"{declared})" for a in calls if not ok(a)]
    if case in ("runner", "placeholder", "setup-cmd") and not calls:
        out.append(f"step {step} started nothing, but its binding ({case}) declares commands")
    return out


def _context(tmp_path: Path, step: str) -> tuple[Context, FakeRunner]:
    repo = make_checkout(tmp_path)
    runner = FakeRunner(repo)  # its `pursue ingest check` probe answers 1: approve runs
    root = tmp_path / "data-root"
    root.mkdir()
    if step == "commit":
        (repo / "data" / "manifests" / "latest.json").write_text('{"cards": [1]}\n')
    ctx = Context(
        SHA, repo, runner, {"PURSUE_DATA_ROOT": str(root)}, lambda _r: 0,
        Eligibility("eligible", None, fields_changed=["description"],
                    summary={"field_only_changes": 1}),
        {name: Step(name) for name in STEP_NAMES}, receipt(),
        ship_python=str(make_ship_python(tmp_path)))
    return ctx, runner


def run_step(tmp_path: Path, step: str) -> list[list[str]]:
    """Run one step function on its own; the commands it started, in order."""
    ctx, runner = _context(tmp_path, step)
    getattr(rs, step.replace("-", "_"))(ctx)
    return runner.calls


def test_every_step_is_checked_in_exactly_one_case(registry: Registry) -> None:
    for step in STEP_NAMES:
        assert case_of(step, registry) in {
            "runner", "placeholder", "in-process", "in-process-fetch", "setup", "setup-cmd"}
        assert callable(getattr(rs, step.replace("-", "_")))
    expected = {"data-root-preflight": "in-process", "scope-preview": "in-process",
                "approve": "setup-cmd", "dry-run-scope": "placeholder",
                "storage-verify": "runner", "ocr-preflight": "setup",
                "promote": "setup-cmd", "ship-ready": "runner", "web-tests": "setup",
                "commit": "setup-cmd", "freshness-recheck": "in-process-fetch"}
    assert {s: case_of(s, registry) for s in STEP_NAMES} == expected


@pytest.mark.parametrize("step", STEP_NAMES)
def test_a_step_starts_only_what_its_binding_declares(
        tmp_path: Path, registry: Registry, step: str) -> None:
    calls = run_step(tmp_path, step)
    assert binding_problems(step, registry, calls) == []


# ---- red check: a binding that differs from the code is named ---------------

def _with_setup_cmd(registry: Registry, entry: str, cmd: tuple[str, ...]) -> Registry:
    setup = tuple(dataclasses.replace(e, cmd=cmd) if e.surface == "autopilot" and e.entry == entry
                  else e for e in registry.setup)
    return dataclasses.replace(registry, setup=setup)


def test_a_setup_cmd_that_differs_from_the_step_is_named(
        tmp_path: Path, registry: Registry) -> None:
    calls = run_step(tmp_path, "promote")
    altered = _with_setup_cmd(registry, "promote", ("pursue ingest run --tranche <sha> --force",))
    problems = binding_problems("promote", altered, calls)
    assert len(problems) == 1
    assert "step promote" in problems[0] and f"pursue ingest run --tranche {SHA}" in problems[0]


def test_a_row_cmd_that_differs_from_the_step_is_named(
        tmp_path: Path, registry: Registry) -> None:
    calls = run_step(tmp_path, "dry-run-scope")
    rows = tuple(dataclasses.replace(r, cmd="pursue ingest run --tranche <sha>")
                 if r.id == "dry-run-scope" else r for r in registry.rows)
    problems = binding_problems("dry-run-scope", dataclasses.replace(registry, rows=rows), calls)
    assert len(problems) == 1
    assert "step dry-run-scope" in problems[0] and "--dry-run" in problems[0]


def test_a_step_that_starts_something_its_no_cmd_binding_omits_is_named(
        tmp_path: Path, registry: Registry) -> None:
    problems = binding_problems("web-tests", registry, [["git", "push"]])
    assert problems and "step web-tests" in problems[0] and "git push" in problems[0]


def test_a_final_paths_placeholder_needs_at_least_one_path() -> None:
    assert matches("git add --all -- <paths>", ["git", "add", "--all", "--", "a", "b"])
    assert not matches("git add --all -- <paths>", ["git", "add", "--all", "--"])
    assert not matches("pursue ingest run --tranche <sha>", ["pursue", "ingest", "run"])
