"""Check each registry row's declared ``reads`` against what its command reaches.

``undeclared_reads`` follows every row's ``cmd`` (``gate_reads_follow``) and
greps the text it reaches for the backup tokens (``gate_audit.BACKUP_TOKENS``),
comment lines left out. A token is declared when the cmd itself names it, or
the ``reads`` of any row with that cmd does: rows sharing a cmd are one
command, and a backup read is declared on the warn row that names the WARN it
prints. The ``reads`` vocabulary is the registry's own, matched by substring
(``BACKUP_R2_`` in ``BACKUP_R2_ credentials``). Nothing is run.

``NOT_READS`` lists the (file, token) pairs where the token is named but not
read, each with why; ``stale_not_reads`` fails an entry whose file no longer
holds its token, so the list can only shrink.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from pursue_index.gates.registry import GateRow, Registry
from tests.support.gate_audit import BACKUP_TOKENS
from tests.support.gate_reads_follow import follow

__all__ = ["NOT_READS", "stale_not_reads", "undeclared_reads"]

NOT_READS: dict[tuple[str, str], str] = {
    ("src/pursue_index/config/settings.py", "r2-mirror"):
        "defines the r2_mirror_dir path for its callers; importing settings reads nothing",
}
_JS = (".mjs", ".js", ".cjs", ".ts")


def _code(where: str, text: str) -> str:
    """``text`` without its whole-line comments."""
    marks = ("//", "/*", "*") if where.endswith(_JS) else ("#",) if where.endswith(".py") else ()
    if not marks:
        return text
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith(marks))


def _groups(registry: Registry) -> dict[str, list[GateRow]]:
    groups: dict[str, list[GateRow]] = {}
    for row in registry.rows:
        groups.setdefault(row.cmd, []).append(row)
    return groups


def _missing(cmd: str, rows: list[GateRow]) -> list[str]:
    declared = " ".join([cmd, *(r for row in rows for r in row.reads)])
    return [t for t in BACKUP_TOKENS if t not in declared]


def undeclared_reads(registry: Registry, root: Path,
                     not_reads: Mapping[tuple[str, str], str] = NOT_READS) -> list[str]:
    """One message per (cmd, token, file) its rows' ``reads`` do not declare."""
    out: list[str] = []
    for cmd, rows in _groups(registry).items():
        missing = _missing(cmd, rows)
        seen: set[tuple[str, str]] = set()
        for hit in follow(cmd, root) if missing else []:
            code = _code(hit.where, hit.text)
            for token in missing:
                key = (hit.where, token)
                if token in code and key not in seen and key not in not_reads:
                    seen.add(key)
                    out.append(f"row {rows[0].id!r} reaches {token!r} in {hit.where} "
                               f"(via {hit.via or 'cmd'}); "
                               "no row with its cmd declares it in reads")
    return out


def stale_not_reads(root: Path,
                    not_reads: Mapping[tuple[str, str], str] = NOT_READS) -> list[str]:
    """``not_reads`` entries whose file no longer holds the token."""
    out = []
    for where, token in not_reads:
        path = Path(root) / where
        if not path.is_file() or token not in _code(where, path.read_text(encoding="utf-8")):
            out.append(f"not-a-read entry {(where, token)!r} no longer holds the token; "
                       "remove it")
    return out
