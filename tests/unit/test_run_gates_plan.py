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


def _registry(tmp_path: Path, *rows: tuple[str, str, str, str, str]) -> Path:
    """rows: (id, cmd, class, surfaces, after-yaml-or-empty)."""
    body = []
    for rid, cmd, cls, surf, after in rows:
        extra = (_BLOCK if cls == "block" else "") + (f"    after: {after}\n" if after else "")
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
