"""Load and validate ``gates/checks.yaml``: every ship-path check and its class.

The class rule:

* ``block``: a failure means the public site is wrong, broken or unsafe, or
  leaks something private. The row names its ``harm`` and the ``decision``
  that ratified it.
* ``warn``: completeness, provenance, backup or archive state, QC coverage,
  freshness. It never changes an exit code.

New rows default to ``warn``; a row with no ``class`` is refused so the
choice is always written down. Besides ``checks``, the file lists ``setup``
entries (a surface step that runs no check, such as a dependency install),
``unruled`` rows (a recorded misfit with the class rule, awaiting a ruling) and
``ruled`` rows (a block row whose backup read has a ruling that keeps it
blocking; the row keeps its declared reads, so nothing is hidden).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

__all__ = ["CLASSES", "HARMS", "SURFACES", "GateRow", "Registry", "RegistryError",
           "PHASES", "RuledEntry", "SetupEntry", "UnruledEntry", "load_registry"]

CLASSES = ("block", "warn")
HARMS = ("wrong", "broken", "unsafe", "leak")
SURFACES = ("ship-ready", "release-gate", "autopilot")
_REQUIRED = ("id", "cmd", "reason", "reads", "surfaces")
_OPTIONAL = ("class", "harm", "decision", "after", "exempt", "phase")
PHASES = ("pre-install", "post-install")


class RegistryError(ValueError):
    """The registry file is malformed, or a row breaks the schema."""


@dataclass(frozen=True)
class GateRow:
    id: str
    cmd: str
    cls: str
    reason: str
    reads: tuple[str, ...]
    surfaces: dict[str, tuple[str, ...]]
    harm: str | None = None
    decision: str | None = None
    after: tuple[str, ...] = ()
    exempt: dict[str, str] | None = None
    phase: str | None = None  # "pre-install", or None for a row that runs after the installs


@dataclass(frozen=True)
class SetupEntry:
    surface: str
    entry: str
    reason: str
    cmd: tuple[str, ...] = ()


@dataclass(frozen=True)
class UnruledEntry:
    row: str
    breaks: str


@dataclass(frozen=True)
class RuledEntry:
    row: str
    ruling: str


@dataclass(frozen=True)
class Registry:
    rows: tuple[GateRow, ...]
    setup: tuple[SetupEntry, ...] = ()
    unruled: tuple[UnruledEntry, ...] = ()
    ruled: tuple[RuledEntry, ...] = ()

    def row(self, row_id: str) -> GateRow:
        for r in self.rows:
            if r.id == row_id:
                return r
        raise KeyError(row_id)


def _str_list(value: Any, where: str) -> tuple[str, ...]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise RegistryError(f"{where}: expected a string or a list of strings")
    return tuple(value)


def _surfaces(raw: Any, rid: str) -> dict[str, tuple[str, ...]]:
    if not isinstance(raw, dict):
        raise RegistryError(f"row {rid}: surfaces must map a surface to its entry names")
    unknown = sorted(set(raw) - set(SURFACES))
    if unknown:
        raise RegistryError(f"row {rid}: unknown surface {unknown}; known: {list(SURFACES)}")
    return {s: _str_list(v, f"row {rid}: surfaces.{s}") for s, v in raw.items()}


def _class_fields(raw: dict[str, Any], rid: str) -> str:
    if "class" not in raw:
        raise RegistryError(
            f"row {rid}: no class; new rows default to `warn`: add `class: warn`, "
            "or `class: block` with its harm and decision")
    cls = raw["class"]
    if cls not in CLASSES:
        raise RegistryError(f"row {rid}: class {cls!r} is not one of {list(CLASSES)}")
    if cls == "block":
        if raw.get("harm") not in HARMS:
            raise RegistryError(f"row {rid}: a block row needs harm, one of {list(HARMS)}")
        if not isinstance(raw.get("decision"), str) or not raw["decision"].strip():
            raise RegistryError(f"row {rid}: a block row needs a decision citing its ruling")
    return str(cls)


def _exempt(raw: Any, rid: str) -> dict[str, str] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != {"decision", "read"} or \
            not all(isinstance(v, str) and v.strip() for v in raw.values()):
        raise RegistryError(f"row {rid}: exempt must have exactly a decision and a read")
    return dict(raw)


def _phase(raw: dict[str, Any], rid: str) -> str | None:
    phase = raw.get("phase")
    if phase is not None and phase != "pre-install":
        raise RegistryError(f"row {rid}: phase must be `pre-install` or absent, got {phase!r}")
    return phase


def _row(raw: Any, index: int) -> GateRow:
    if not isinstance(raw, dict):
        raise RegistryError(f"checks[{index}]: a row must be a mapping")
    rid = str(raw.get("id") or f"checks[{index}]")
    missing = [f for f in _REQUIRED if f not in raw]
    if missing:
        raise RegistryError(f"row {rid}: missing field(s) {missing}")
    unknown = sorted(set(raw) - set(_REQUIRED) - set(_OPTIONAL))
    if unknown:
        raise RegistryError(f"row {rid}: unknown field(s) {unknown}")
    cls = _class_fields(raw, rid)
    return GateRow(
        id=rid, cmd=str(raw["cmd"]), cls=cls, reason=str(raw["reason"]),
        reads=_str_list(raw["reads"], f"row {rid}: reads") if raw["reads"] else (),
        surfaces=_surfaces(raw["surfaces"], rid),
        harm=raw.get("harm"), decision=raw.get("decision"),
        after=_str_list(raw["after"], f"row {rid}: after") if raw.get("after") else (),
        exempt=_exempt(raw.get("exempt"), rid), phase=_phase(raw, rid),
    )


def _entries(raw: Any, name: str, fields: tuple[str, ...],
             optional: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    raw = raw or []
    if not isinstance(raw, list):
        raise RegistryError(f"{name} must be a list")
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or not set(fields) <= set(item) \
                or set(item) - set(fields) - set(optional):
            expected = list(fields) + [f"{o} (optional)" for o in optional]
            raise RegistryError(f"{name}[{i}]: expected exactly the fields {expected}")
    return raw


def _setup_entry(raw: dict[str, Any]) -> SetupEntry:
    """A setup entry; its optional ``cmd`` is a string or a list of strings."""
    cmd = raw.get("cmd", ())
    if "cmd" in raw:
        items = [cmd] if isinstance(cmd, str) else cmd
        if not isinstance(items, list) or not items \
                or not all(isinstance(c, str) and c.strip() for c in items):
            raise RegistryError(
                f"setup entry {raw['entry']!r}: cmd must be one non-empty command string "
                f"or a non-empty list of them, got {cmd!r}; a step with no cmd is declared "
                "to start nothing, so an empty cmd would declare nothing. "
                "fix: write the command template(s) the step starts, or omit cmd. "
                "There is no bypass: the loader always refuses it.")
        cmd = tuple(items)
    return SetupEntry(surface=raw["surface"], entry=raw["entry"], reason=raw["reason"],
                      cmd=tuple(cmd))


def _check_ruled(ruled: list[RuledEntry], unruled: list[UnruledEntry],
                 seen: set[str]) -> None:
    pending = {u.row for u in unruled}
    for r in ruled:
        if r.row not in seen:
            raise RegistryError(f"ruled names unknown row {r.row!r}")
        if not isinstance(r.ruling, str) or not r.ruling.strip():
            raise RegistryError(f"ruled entry for {r.row!r} has an empty ruling")
        if r.row in pending:
            raise RegistryError(f"row {r.row!r} is in both ruled and unruled")


def _cross_check(rows: list[GateRow], setup: list[SetupEntry],
                 unruled: list[UnruledEntry], ruled: list[RuledEntry]) -> None:
    seen: set[str] = set()
    for r in rows:
        if r.id in seen:
            raise RegistryError(f"duplicate id {r.id!r}")
        seen.add(r.id)
    for r in rows:
        for dep in r.after:
            if dep not in seen:
                raise RegistryError(f"row {r.id}: after names unknown row {dep!r}")
    for s in setup:
        if s.surface not in SURFACES:
            raise RegistryError(f"setup entry {s.entry!r}: unknown surface {s.surface!r}")
    for u in unruled:
        if u.row not in seen:
            raise RegistryError(f"unruled names unknown row {u.row!r}")
    _check_ruled(ruled, unruled, seen)


def load_registry(path: Path) -> Registry:
    """Parse and validate the registry at ``path``; raises :class:`RegistryError`."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("checks"), list):
        raise RegistryError(f"{path}: expected a mapping with a `checks` list")
    if data.get("version") != 1 or isinstance(data.get("version"), bool):
        raise RegistryError(f"{path}: version must be 1, got {data.get('version')!r}")
    rows = [_row(raw, i) for i, raw in enumerate(data["checks"])]
    setup = [_setup_entry(e) for e in _entries(data.get("setup"), "setup",
                                                ("surface", "entry", "reason"), ("cmd",))]
    unruled = [UnruledEntry(**e) for e in _entries(data.get("unruled"), "unruled",
                                                    ("row", "breaks"))]
    ruled = [RuledEntry(**e) for e in _entries(data.get("ruled"), "ruled",
                                                ("row", "ruling"))]
    _cross_check(rows, setup, unruled, ruled)
    return Registry(tuple(rows), tuple(setup), tuple(unruled), tuple(ruled))
