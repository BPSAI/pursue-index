"""Fakes for the autopilot's gate-runner calls (``scripts/run_gates.py``).

A gate-runner call is ``python scripts/run_gates.py --surface autopilot
--class all --entry <step> --json <record>``. These handlers answer it the way
the runner does: an exit code, and a result record (``scripts/_gate_record.py``)
written to the ``--json`` path.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path

from pursue_index.tranche_autopilot.runner import CommandResult

Handler = Callable[[Sequence[str], Path], CommandResult]
GATES_SCRIPT = "scripts/run_gates.py"


def gate_row(rid: str, status: str = "pass", cls: str = "block",
             warn_lines: Sequence[str] = (), tail: Sequence[str] = ()) -> dict:
    """One row of the runner's result record (scripts/_gate_record.py)."""
    return {"id": rid, "cls": cls, "cmd": f"cmd-of-{rid}", "status": status,
            "exit_code": 0 if status == "pass" else 1, "warn_lines": list(warn_lines),
            "output_tail": list(tail)}


def gate_record(code: int, rows: Sequence[dict] = (), out: str = "",
                write: bool = True) -> Handler:
    """A gate-runner handler: exit ``code``, writing a record of ``rows``."""
    def handle(argv: Sequence[str], cwd: Path) -> CommandResult:
        if write:
            doc = {"surface": "autopilot", "class": "all",
                   "entry": argv[list(argv).index("--entry") + 1],
                   "blocked": code != 0,
                   "failed": [r["id"] for r in rows if r["status"] == "fail"],
                   "warnings": [r["id"] for r in rows if r["status"] == "warn"],
                   "rows": list(rows)}
            Path(argv[list(argv).index("--json") + 1]).write_text(json.dumps(doc))
        return CommandResult(code, out)
    return handle


def as_gate(handler: Handler) -> Handler:
    """A gate-runner handler from a plain one: ``handler``'s side effects and
    exit code, with a record whose one row (the entry) passes or fails by it."""
    def handle(argv: Sequence[str], cwd: Path) -> CommandResult:
        result = handler(argv, cwd)
        entry = list(argv)[list(argv).index("--entry") + 1]
        status = "pass" if result.returncode == 0 else "fail"
        gate_record(result.returncode, [gate_row(entry, status)])(argv, cwd)
        return result
    return handle


def gate_entry(argv: Sequence[str]) -> str | None:
    """The ``--entry`` of a gate-runner call (whichever interpreter runs it), or
    None for any other command."""
    if list(argv[1:2]) != [GATES_SCRIPT]:  # argv[0]: "python" or the ship interpreter
        return None
    return list(argv)[list(argv).index("--entry") + 1]
