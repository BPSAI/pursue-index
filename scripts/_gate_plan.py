"""Plan a gate run: the registry rows a surface runs, as commands in order.

Used by ``scripts/run_gates.py``. Stdlib plus PyYAML only: the registry loader
(``src/pursue_index/gates/registry.py``) is loaded by file path, so planning
never imports the ``pursue_index`` package or its third-party dependencies.

* **Selection.** The rows whose ``surfaces`` name the surface; with
  ``entry``, only those whose entries on that surface include it (the
  autopilot makes one call per check step, so each call gets only the
  environment its own rows need).
* **One run per command.** Rows that share a ``cmd`` (a block row and the warn
  rows it prints WARN lines for) are one :class:`Group`, run once.
* **Class.** ``block`` takes every command with at least one block row, its
  warn rows riding along; ``warn`` takes the commands whose rows are all warn;
  ``all`` takes both. So a surface that runs a block step then a warn step
  runs each command exactly once, and no block check runs where its failure
  could be swallowed.
* **Order.** ``after:`` edges between selected rows, then registry order among
  commands that are free to run. An ``after:`` naming a row this run does not
  select is ignored (the surface does not run it).
* **Phase.** A row marked ``phase: pre-install`` needs no installed
  dependencies; any other row is post-install. ``phase`` keeps only that
  phase's rows, so a job can run the first before its installs and the second
  after; none keeps all. A pre-install row ``after:`` a post-install row on the
  surface could never run first, so it is a :class:`PlanError`.
"""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

REPO = Path(__file__).resolve().parents[1]
REGISTRY = REPO / "gates" / "checks.yaml"
_LOADER = REPO / "src" / "pursue_index" / "gates" / "registry.py"
CLASSES = ("block", "warn", "all")
PHASES = ("pre-install", "post-install")


class PlanError(ValueError):
    """The run cannot be planned: an unknown row, a cycle, a bad registry."""


@dataclass(frozen=True)
class Group:
    """One distinct command and the rows it decides."""

    cmd: str
    rows: tuple[Any, ...]

    @property
    def blocks(self) -> bool:
        return any(r.cls == "block" for r in self.rows)

    def label(self, surface: str) -> str:
        names = {e for r in self.rows for e in r.surfaces.get(surface, ())}
        return ", ".join(sorted(names))


def _loader() -> ModuleType:
    name = "_gate_registry_loader"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, _LOADER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses resolve annotations through it
    spec.loader.exec_module(mod)
    return mod


def load(path: Path = REGISTRY) -> Any:
    """The validated registry at ``path``; a schema error is a :class:`PlanError`."""
    loader = _loader()
    try:
        return loader.load_registry(Path(path))
    except loader.RegistryError as exc:
        raise PlanError(str(exc)) from exc


def _groups(rows: list[Any]) -> list[Group]:
    by_cmd: dict[str, list[Any]] = {}
    for r in rows:
        by_cmd.setdefault(r.cmd, []).append(r)
    return [Group(cmd, tuple(members)) for cmd, members in by_cmd.items()]


def _wanted(group: Group, cls: str) -> bool:
    return cls == "all" or (cls == "block") == group.blocks


def _order(groups: list[Group]) -> list[Group]:
    """Kahn's algorithm over ``after:``; registry order breaks ties."""
    home = {r.id: i for i, g in enumerate(groups) for r in g.rows}
    deps = [{home[d] for r in g.rows for d in r.after if d in home} - {i}
            for i, g in enumerate(groups)]
    done: list[int] = []
    while len(done) < len(groups):
        ready = [i for i in range(len(groups)) if i not in done and deps[i] <= set(done)]
        if not ready:
            stuck = sorted(r.id for i, g in enumerate(groups) if i not in done for r in g.rows)
            raise PlanError(f"after: has a cycle among {stuck}")
        done.append(ready[0])
    return [groups[i] for i in done]


def _on_surface(registry: Any, surface: str, entry: str | None) -> list[Any]:
    rows = [r for r in registry.rows if surface in r.surfaces]
    if entry is None:
        return rows
    picked = [r for r in rows if entry in r.surfaces[surface]]
    if not picked:
        raise PlanError(f"--entry {entry!r}: no row on surface {surface} names it")
    return picked


def _check_phases(rows: list[Any], surface: str) -> None:
    """A pre-install row may not wait for a post-install row of the surface."""
    late = {r.id for r in rows if r.phase != "pre-install"}
    for r in rows:
        bad = [d for d in r.after if r.phase == "pre-install" and d in late]
        if bad:
            raise PlanError(
                f"row {r.id} is pre-install but runs after post-install row(s) {bad} "
                f"on {surface}: drop its `phase: pre-install` or its `after:` (a "
                "pre-install row runs before the dependency install)")


def plan(registry: Any, surface: str, cls: str, only: str | None = None,
         entry: str | None = None, phase: str | None = None) -> list[Group]:
    """The commands ``surface`` runs for ``cls``, in order; ``only`` picks one row,
    ``entry`` the rows bound to that one surface entry, ``phase`` one install phase."""
    if phase is not None and phase not in PHASES:
        raise PlanError(f"--phase {phase!r}: expected one of {list(PHASES)}")
    rows = _on_surface(registry, surface, entry)
    _check_phases([r for r in registry.rows if surface in r.surfaces], surface)
    if phase is not None:
        rows = [r for r in rows if (r.phase == "pre-install") == (phase == "pre-install")]
    groups = _groups(rows)
    if only is not None:
        if only not in {r.id for r in registry.rows}:
            raise PlanError(f"--only {only!r}: no such row in the registry")
        picked = [g for g in groups if only in {r.id for r in g.rows}]
        if not picked:
            raise PlanError(f"--only {only!r}: not on surface {surface}")
        return picked
    return _order([g for g in groups if _wanted(g, cls)])
