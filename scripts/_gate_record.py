"""The result record of a gate run: one status per row, its summary and JSON.

Used by ``scripts/run_gates.py``; stdlib only. Statuses:

* ``pass``: the row's command exited 0.
* ``fail``: a ``block`` row whose command exited non-zero. The run is blocked.
* ``warn``: a ``warn`` row whose own command exited non-zero.
* ``shared``: a ``warn`` row that shares its command with a ``block`` row.
  That command prints its own WARN lines; they are passed through and kept
  here as ``warn_lines``. Its exit code is the block row's to judge.
* ``not run``: after a ``block`` failure. ``run by the surface``: an
  in-process step, which the surface runs itself. ``planned``: a dry run.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

__all__ = ["Record", "RowResult", "annotation", "escape_data", "escape_property"]


def escape_data(text: str) -> str:
    """Workflow-command message text: ``%``, CR and LF are encoded."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def escape_property(text: str) -> str:
    """Workflow-command property value: also ``:`` and ``,``."""
    return escape_data(text).replace(":", "%3A").replace(",", "%2C")


def annotation(kind: str, title: str, message: str) -> str:
    return f"::{kind} title={escape_property(title)}::{escape_data(message)}"


def _in_actions() -> bool:
    return os.environ.get("GITHUB_ACTIONS") == "true"


@dataclass
class RowResult:
    id: str
    cls: str
    cmd: str
    status: str
    exit_code: int | None = None
    warn_lines: list[str] = field(default_factory=list)
    output_tail: list[str] = field(default_factory=list)


class Record:
    def __init__(self, surface: str, redact: Callable[[str], str] | None = None) -> None:
        self.surface = surface
        # The scrubber for output tails, applied before a tail is stored.
        self._redact = redact or (lambda text: text)
        self.rows: list[RowResult] = []
        self.blocked = False

    def skip(self, group: Any, why: str) -> None:
        self.rows += [RowResult(r.id, r.cls, r.cmd, why) for r in group.rows]

    def judge(self, group: Any, code: int, tail: list[str],
              planned: bool = False) -> list[str]:
        """Record ``group``'s rows for exit ``code``; return the lines to print."""
        lines: list[str] = []
        # Redact the joined text once: a private key spans lines, so a
        # line-by-line pass never sees its BEGIN..END block whole.
        tail = self._redact("\n".join(tail)).split("\n") if tail else []
        warned = [ln for ln in tail if "WARN" in ln]
        for r in group.rows:
            res = RowResult(r.id, r.cls, r.cmd, "planned" if planned else "pass", code)
            if r.cls == "warn" and group.blocks:
                res.status, res.warn_lines = "shared", warned
            elif code != 0:
                res.status, res.output_tail = ("fail" if r.cls == "block" else "warn"), tail
                lines += self._report(r, code)
            self.rows.append(res)
        self.blocked = self.blocked or (
            any(r.cls == "block" for r in group.rows) and code != 0)
        return lines

    @staticmethod
    def _report(row: Any, code: int) -> list[str]:
        if row.cls == "warn":
            note = [annotation("warning", row.id, row.reason)] if _in_actions() else []
            return [f"WARN: {row.id}: {row.reason}", *note]
        note = [annotation("error", row.id, row.reason)] if _in_actions() else []
        return [f"FAIL: {row.id}: {row.reason} (exit {code})", *note]

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.rows:
            out[r.status] = out.get(r.status, 0) + 1
        return out

    def summary(self, cls: str) -> list[str]:
        lines = [f"  {r.status:<8} {r.cls:<5} {r.id}" for r in self.rows]
        tally = ", ".join(f"{n} {s}" for s, n in self.counts().items()) or "no rows"
        verdict = "BLOCKED" if self.blocked else "ok"
        return [*lines, f"run_gates: {self.surface} --class {cls}: {tally}: {verdict}"]

    def as_dict(self, cls: str, entry: str | None = None) -> dict[str, Any]:
        return {
            "surface": self.surface, "class": cls, "entry": entry, "blocked": self.blocked,
            "failed": [r.id for r in self.rows if r.status == "fail"],
            "warnings": [r.id for r in self.rows if r.status == "warn"],
            "rows": [asdict(r) for r in self.rows],
        }

    def write(self, path: Path, cls: str, entry: str | None = None) -> None:
        text = json.dumps(self.as_dict(cls, entry), indent=2) + "\n"
        Path(path).write_text(text, encoding="utf-8")
