"""Audit the registry against the surfaces: what is undeclared, stale or misclassed.

Each function returns a list of messages, one per offender, naming it. An
empty list is a pass. The meta-test ``tests/unit/test_gate_registry_complete.py`` runs these
on the repo, so a new check with no row, or a ``block`` row that reads
backup-archive state, fails the required Python suite.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from pursue_index.gates.registry import GateRow, Registry

__all__ = ["BACKUP_TOKENS", "SUBSET_ROW", "backup_read_violations", "stale_bindings",
           "stale_unruled", "undeclared_entries", "undeclared_scripts"]

# Names a blocking row may not read: backup-archive state (D-100 item 12).
BACKUP_TOKENS = ("asset-bytes-registry.jsonl", "BACKUP_R2_", "r2-mirror",
                 "PURSUE_STRICT_INVARIANTS")
# The byte-history subset-of-manifest row: blocking, and its reads are exactly these.
SUBSET_ROW = ("byte-history-in-manifest", ("manifest", "byte-history"))
_EXEMPT_DECISION = re.compile(r"^D-100-E7 row \d+\b")
_WHERE = "has no row in gates/checks.yaml"


def _bound(registry: Registry, surface: str) -> set[str]:
    names = {e for r in registry.rows for e in r.surfaces.get(surface, ())}
    return names | {s.entry for s in registry.setup if s.surface == surface}


def undeclared_entries(registry: Registry, surface: str, entries: Iterable[str]) -> list[str]:
    """Surface entries that no row (and no setup entry) declares."""
    bound = _bound(registry, surface)
    return [f"{surface} entry {e!r} {_WHERE}" for e in entries if e not in bound]


def stale_bindings(registry: Registry, surface: str, entries: Iterable[str]) -> list[str]:
    """Rows or setup entries naming a surface entry that no longer exists."""
    present = set(entries)
    return [f"{surface} entry {e!r} is declared but not on the surface"
            for e in sorted(_bound(registry, surface) - present)]


def undeclared_scripts(registry: Registry, scripts: Iterable[str]) -> list[str]:
    """``test:*`` scripts that no row's ``cmd`` runs."""
    return [f"web/package.json script {s!r} {_WHERE}" for s in scripts
            if not any(re.search(rf"npm run {re.escape(s)}(?![\w:-])", r.cmd)
                       for r in registry.rows)]


def _backup_names(row: GateRow) -> list[str]:
    text = " ".join((row.cmd, *row.reads))
    return [t for t in BACKUP_TOKENS if t in text]


def _valid_exempt(row: GateRow) -> bool:
    ex = row.exempt
    return bool(ex and _EXEMPT_DECISION.match(ex["decision"])
                and "byte-sha comparison" in ex["read"] and "not backup state" in ex["read"])


def _excused(row: GateRow, unruled: set[str]) -> bool:
    is_subset_row = (row.id, row.reads) == SUBSET_ROW
    return is_subset_row or _valid_exempt(row) or row.id in unruled


def backup_read_violations(registry: Registry) -> list[str]:
    """``block`` rows whose cmd or reads name backup state, with no excuse."""
    unruled = {u.row for u in registry.unruled}
    out = []
    for row in registry.rows:
        names = _backup_names(row) if row.cls == "block" else []
        if names and not _excused(row, unruled):
            out.append(f"block row {row.id!r} reads backup state ({', '.join(names)}) "
                       "with no valid exempt")
    return out


def stale_unruled(registry: Registry) -> list[str]:
    """``unruled`` entries whose row no longer breaks the rule: remove them."""
    return [f"unruled row {u.row!r} no longer reads backup state as a block row; remove it"
            for u in registry.unruled
            if (row := registry.row(u.row)).cls != "block" or not _backup_names(row)]
