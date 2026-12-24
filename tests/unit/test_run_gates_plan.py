"""``scripts/run_gates.py`` plans a run: which commands, in what order, once each.

Selection is by surface and class; rows that share a ``cmd`` are one command,
run once; ``after:`` orders the commands, never the file order alone.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    path = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


plan_mod = _load("_gate_plan")

_ROW = """\
  - id: {id}
    cmd: {cmd}
    class: {cls}
{extra}    reason: {id} reason
    reads: [x]
    surfaces: {surfaces}
"""
_BLOCK = "    harm: wrong\n    decision: D-100-E7 row 1\n"


def _registry(tmp_path: Path, *rows: tuple[str, ...]) -> Path:
    """rows: (id, cmd, class, surfaces, after-yaml-or-empty[, phase])."""
    body = []
    for rid, cmd, cls, surf, after, *phase in rows:
        extra = (_BLOCK if cls == "block" else "") + (f"    after: {after}\n" if after else "")
        extra += f"    phase: {phase[0]}\n" if phase else ""
        body.append(_ROW.format(id=rid, cmd=cmd, cls=cls, extra=extra, surfaces=surf))
    path = tmp_path / "checks.yaml"
    path.write_text("version: 1\nchecks:\n" + "".join(body), encoding="utf-8")
    return path


def _ids(groups) -> list[list[str]]:
    return [[r.id for r in g.rows] for g in groups]


def test_selects_the_surface_rows_and_groups_a_shared_cmd(tmp_path: Path) -> None:
    reg = plan_mod.load(_registry(
        tmp_path,
        ("a", "make a", "block", "{ship-ready: a}", ""),
        ("a-warn", "make a", "warn", "{ship-ready: a}", ""),
        ("b", "make b", "block", "{release-gate: b}", ""),
    ))
    groups = plan_mod.plan(reg, "ship-ready", "all")
    assert _ids(groups) == [["a", "a-warn"]]
    assert groups[0].cmd == "make a"


def test_class_block_takes_every_cmd_with_a_block_row(tmp_path: Path) -> None:
    reg = plan_mod.load(_registry(
        tmp_path,
        ("a", "make a", "block", "{ship-ready: a}", ""),
        ("a-warn", "make a", "warn", "{ship-ready: a}", ""),
        ("w", "make w", "warn", "{ship-ready: w}", ""),
    ))
    assert _ids(plan_mod.plan(reg, "ship-ready", "block")) == [["a", "a-warn"]]
    # A cmd shared with a block row runs in the block step only: never twice,
    # and never in the warn step, where its failure would be swallowed.
    assert _ids(plan_mod.plan(reg, "ship-ready", "warn")) == [["w"]]


def test_after_orders_commands_against_the_file_order(tmp_path: Path) -> None:
    reg = plan_mod.load(_registry(
        tmp_path,
        ("late", "make late", "block", "{ship-ready: x}", "[early]"),
        ("early", "make early", "block", "{ship-ready: x}", ""),
    ))
    assert _ids(plan_mod.plan(reg, "ship-ready", "all")) == [["early"], ["late"]]


def test_after_naming_a_row_off_the_selection_is_ignored(tmp_path: Path) -> None:
    reg = plan_mod.load(_registry(
        tmp_path,
        ("late", "make late", "block", "{release-gate: x}", "[early]"),
        ("early", "make early", "block", "{ship-ready: x}", ""),
    ))
    assert _ids(plan_mod.plan(reg, "release-gate", "all")) == [["late"]]


def test_only_runs_one_row_and_refuses_an_unknown_id(tmp_path: Path) -> None:
    reg = plan_mod.load(_registry(
        tmp_path,
        ("a", "make a", "block", "{ship-ready: a}", ""),
        ("b", "make b", "warn", "{ship-ready: b}", "[a]"),
    ))
    assert _ids(plan_mod.plan(reg, "ship-ready", "all", only="b")) == [["b"]]
    with pytest.raises(plan_mod.PlanError, match="'nope'"):
        plan_mod.plan(reg, "ship-ready", "all", only="nope")
    with pytest.raises(plan_mod.PlanError, match="not on surface release-gate"):
        plan_mod.plan(reg, "release-gate", "all", only="a")


def _phased(tmp_path: Path):
    return plan_mod.load(_registry(
        tmp_path,
        ("early", "python early.py", "block", "{release-gate: e}", "", "pre-install"),
        ("early-warn", "python early.py", "warn", "{release-gate: e}", "", "pre-install"),
        ("late", "npm test", "block", "{release-gate: l}", ""),
        ("later", "pytest later", "block", "{release-gate: l}", "[late]"),
    ))


def test_phase_keeps_only_that_phases_rows(tmp_path: Path) -> None:
    reg = _phased(tmp_path)
    pre = plan_mod.plan(reg, "release-gate", "block", phase="pre-install")
    assert _ids(pre) == [["early", "early-warn"]]
    post = plan_mod.plan(reg, "release-gate", "block", phase="post-install")
    assert _ids(post) == [["late"], ["later"]]
    every = plan_mod.plan(reg, "release-gate", "block", phase=None)
    assert _ids(every) == [["early", "early-warn"], ["late"], ["later"]]
    assert _ids(plan_mod.plan(reg, "release-gate", "block")) == _ids(every)


def test_a_pre_install_row_after_a_post_install_row_is_refused(tmp_path: Path) -> None:
    reg = plan_mod.load(_registry(
        tmp_path,
        ("late", "npm test", "block", "{release-gate: l}", ""),
        ("early", "python early.py", "block", "{release-gate: e}", "[late]", "pre-install"),
    ))
    for phase in (None, "pre-install", "post-install"):
        with pytest.raises(plan_mod.PlanError, match="early.*pre-install.*late"):
            plan_mod.plan(reg, "release-gate", "block", phase=phase)


def test_a_pre_install_row_after_a_pre_install_row_is_planned(tmp_path: Path) -> None:
    reg = plan_mod.load(_registry(
        tmp_path,
        ("a", "python a.py", "block", "{release-gate: a}", "", "pre-install"),
        ("b", "python b.py", "block", "{release-gate: b}", "[a]", "pre-install"),
    ))
    got = plan_mod.plan(reg, "release-gate", "block", phase="pre-install")
    assert _ids(got) == [["a"], ["b"]]


def test_an_unknown_phase_value_is_a_registry_error(tmp_path: Path) -> None:
    path = _registry(tmp_path, ("a", "python a.py", "block", "{release-gate: a}", "", "later"))
    with pytest.raises(plan_mod.PlanError, match="phase"):
        plan_mod.load(path)
