"""The autopilot's check steps, run through the gate runner.

Each check step is one call of ``scripts/run_gates.py --surface autopilot
--class all --entry <step> --json <record>``: the registry
(``gates/checks.yaml``) decides which rows the step runs and what each failing
row means. The runner exits non-zero only when a ``block`` row fails; its
result record names that row. A failing ``warn`` row (or a ``warn`` row whose
WARN lines a shared block command printed) does not stop the tick: it is
returned here and lands in the result document's ``warnings``.

One call per step, so each call gets only the environment its own rows need:
only the storage-verify call is given the storage credentials. The record is
written to a temporary directory outside the checkout and never committed.
"""

from __future__ import annotations

import json
import shlex
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pursue_index.tranche_autopilot.outcome import AutopilotStopError, ExitCode
from pursue_index.tranche_autopilot.result import Step, redact
from pursue_index.tranche_autopilot.runner import PYTHON, CommandResult, Runner

__all__ = ["GATES_SCRIPT", "gate_argv", "read_record", "run_entry", "tail", "warnings_of"]

GATES_SCRIPT = "scripts/run_gates.py"
_DETAIL_CHARS = 600
_WARN_CHARS = 300


def tail(result: CommandResult) -> str:
    """The end of a command's output, redacted first: a cut could split a
    secret from its prefix."""
    text = redact((result.stderr or result.stdout or "").strip())
    return text[-_DETAIL_CHARS:]


def gate_argv(entry: str, record: Path, python: str = PYTHON) -> list[str]:
    """The runner call for one autopilot entry, writing its record to ``record``,
    under ``python`` (the engine's own interpreter unless one is named)."""
    return [python, GATES_SCRIPT, "--surface", "autopilot", "--class", "all",
            "--entry", entry, "--json", str(record)]


def read_record(path: Path) -> dict[str, Any] | None:
    """The runner's result record, or None when it is missing or malformed."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("rows"), list) \
            or not isinstance(doc.get("failed"), list):
        return None
    if not all(isinstance(r, dict) for r in doc["rows"]):
        return None
    return doc


def _warn_detail(lines: list[Any]) -> str:
    kept = [str(x).strip() for x in lines if str(x).strip()][-3:]
    return redact(" | ".join(kept))[-_WARN_CHARS:]


def warnings_of(step: str, record: Mapping[str, Any]) -> list[dict[str, str]]:
    """The record's warnings: each failing warn row, and each warn row whose
    WARN lines its shared block command printed."""
    out = []
    for row in record.get("rows", []):
        status = row.get("status")
        if status == "warn":
            detail = _warn_detail(row.get("output_tail") or [])
        elif status == "shared" and row.get("warn_lines"):
            detail = _warn_detail(row["warn_lines"])
        else:
            continue
        out.append({"step": step, "row": str(row.get("id")), "status": status,
                    "detail": detail})
    return out


def _why(code: int, record: Mapping[str, Any] | None) -> str:
    if record is None:
        return f"the gate runner wrote no result record (exit {code})"
    failed = [str(f) for f in record["failed"]]
    if failed:
        return f"block row {', '.join(failed)} failed (exit {code})"
    return f"the gate runner failed (exit {code})"


def run_entry(runner: Runner, repo_root: Path, step: Step, env: Mapping[str, str],
              timeout: float, warnings: list[dict[str, str]], python: str = PYTHON) -> None:
    """Run ``step``'s registry rows; append its warnings; stop on a block failure.

    Fails closed: a non-zero exit, or an exit 0 with no readable record, stops
    the tick (``GATE_FAILED``) naming the failed block row when there is one.
    """
    with tempfile.TemporaryDirectory(prefix="autopilot-gates-") as tmp:
        argv = gate_argv(step.name, Path(tmp) / "gates.json", python)
        step.command = shlex.join(argv)
        step.start()
        result = runner(argv, cwd=repo_root, timeout=timeout, env=env)
        record = read_record(Path(tmp) / "gates.json")
    if record is not None:
        warnings.extend(warnings_of(step.name, record))
    if result.returncode != 0 or record is None:
        why = _why(result.returncode, record)
        step.finish("failed", f"{why}; {tail(result)}", result.returncode)
        raise AutopilotStopError(ExitCode.GATE_FAILED, f"step {step.name} failed: {why}")
    step.finish("ok", tail(result), 0)
