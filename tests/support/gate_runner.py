"""The gate runner's plan, for tests: ``scripts/_gate_plan.py`` loaded by path.

``make ship-ready`` and ``release-gate.yml`` run their checks through
``scripts/run_gates.py``, so the order a surface runs its checks in is the
runner's plan of the registry, not a Makefile prerequisite line.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

__all__ = ["plan_module", "planned_ids"]

_PLAN = Path(__file__).resolve().parents[2] / "scripts" / "_gate_plan.py"


def plan_module() -> ModuleType:
    name = "_gate_plan_for_tests"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, _PLAN)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def planned_ids(surface: str, cls: str = "all", registry: Any = None) -> list[str]:
    """Row ids in the order the runner runs them on ``surface``."""
    gp = plan_module()
    reg = registry if registry is not None else gp.load()
    return [r.id for g in gp.plan(reg, surface, cls) for r in g.rows]
