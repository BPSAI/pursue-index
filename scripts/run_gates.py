#!/usr/bin/env python3
"""Run the gate registry's checks for one surface: ``gates/checks.yaml``.

    run_gates.py --surface {ship-ready,release-gate,autopilot} --class {block,warn,all}
                 [--entry <name>] [--only <id>] [--json <path>] [--dry-run]

Each selected row's ``cmd`` runs as written, under bash with pipefail, from
the repository root; a leading ``python``, ``pytest`` or ``pursue`` resolves
to the interpreter running this script, and ``make`` rows get it as
``PYTHON``, so the ship-env guard checks the interpreter the ``python`` rows
run under. Rows that share a ``cmd`` run it once (see ``_gate_plan.py`` for
selection, ``--class`` and ``after:`` ordering). ``--entry`` runs only the rows
bound to one entry of the surface (the autopilot calls it once per step).

* A failing ``block`` row exits 1 and stops the run: what follows may depend
  on it (a stamp after a failed build).
* A failing ``warn`` row prints ``WARN: <id>: <reason>`` and, under
  ``GITHUB_ACTIONS``, a ``::warning`` annotation. It never changes the exit
  code.
* The warn rows that share a block row's command are judged by that
  command's own WARN output, which is passed through; the command is never
  run a second time to judge them.
* Exit 2: the run could not be planned (an unknown ``--only`` id, a bad
  registry, an ``after:`` cycle).

``--dry-run`` prints the commands in order and runs none, except that a
``make`` row is expanded with ``make -n``. ``--json`` writes the result record.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from collections import deque
from collections.abc import Callable

import _gate_plan as gp
import _gate_record as rec
from _gate_record import annotation, escape_data, escape_property  # noqa: F401


def _load_redact() -> Callable[[str], str]:
    """``redact`` from its stdlib-only module, loaded by path.

    Importing it as ``pursue_index.tranche_autopilot._redact`` would run the
    package ``__init__`` files (structlog, settings), against ``_gate_plan``'s
    stdlib-plus-PyYAML rule. Only the stored output tail is redacted (see
    ``run``); live output passes through unchanged, by design.
    """
    path = Path(__file__).resolve().parents[1] / "src" / "pursue_index" / "tranche_autopilot" / "_redact.py"
    spec = importlib.util.spec_from_file_location("_gate_redact", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.redact


redact = _load_redact()

SURFACES = ("ship-ready", "release-gate", "autopilot")
_TAIL = 40
_PLACEHOLDER = re.compile(r"<[\w-]+>")
_SHIMS = {"python": "", "pytest": " -m pytest", "pursue": " -m pursue_index.cli.commands"}


def _write_shims(where: Path) -> None:
    exe = shlex.quote(sys.executable)
    for name, tail in _SHIMS.items():
        shim = where / name
        shim.write_text(f'#!/bin/sh\nexec {exe}{tail} "$@"\n', encoding="utf-8")
        shim.chmod(0o755)


def _child_env(shims: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join(p for p in (str(shims), env.get("PATH", "")) if p)
    env["RUN_GATES"] = "1"  # the Makefile leaves ordering to the registry
    env["PYTHON"] = sys.executable  # make rows (the ship-env guard) use this interpreter
    return env


def _execute(cmd: str, env: dict[str, str]) -> tuple[int, list[str]]:
    """Run ``cmd``, passing its output through; return its exit code and tail."""
    bash = shutil.which("bash") or "/bin/bash"
    tail: deque[str] = deque(maxlen=_TAIL)
    sys.stdout.flush()
    proc = subprocess.Popen([bash, "-o", "pipefail", "-c", cmd], cwd=gp.REPO, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            errors="replace")
    assert proc.stdout is not None
    for line in proc.stdout:
        sys.stdout.write(line)
        tail.append(line.rstrip("\n"))
    return proc.wait(), list(tail)


def _runnable(group: gp.Group) -> bool:
    # Steps the surface runs in its own process (the autopilot's in-process
    # checks, a command with a <placeholder>) are not the runner's to run.
    return not (group.cmd.startswith("(in-process)") or _PLACEHOLDER.search(group.cmd))


def _dry_run(group: gp.Group, env: dict[str, str]) -> int:
    if group.cmd.startswith("make "):
        return _execute("make -n " + group.cmd[len("make "):], env)[0]
    print(group.cmd)
    return 0


def run(groups: list[gp.Group], surface: str, dry_run: bool) -> rec.Record:
    # Only the stored tail is redacted; what the child prints is passed
    # through live and unchanged (see ``_execute``).
    record = rec.Record(surface, redact)
    with tempfile.TemporaryDirectory(prefix="run-gates-") as tmp:
        _write_shims(Path(tmp))
        env = _child_env(Path(tmp))
        for group in groups:
            if record.blocked or not _runnable(group):
                record.skip(group, "not run" if record.blocked else "run by the surface")
                continue
            if dry_run:
                record.judge(group, _dry_run(group, env), [], planned=True)
                continue
            print(f"==> [{group.label(surface)}] {', '.join(r.id for r in group.rows)}: "
                  f"{group.cmd}", flush=True)
            code, tail = _execute(group.cmd, env)
            for line in record.judge(group, code, tail):
                print(line, flush=True)
    return record


def _args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    p.add_argument("--surface", required=True, choices=SURFACES)
    p.add_argument("--class", dest="cls", default="all", choices=gp.CLASSES)
    p.add_argument("--phase", choices=gp.PHASES,
                   help="run only the rows of this phase, around the dependency install")
    p.add_argument("--entry", help="run only the rows bound to this surface entry")
    p.add_argument("--only", help="run the command of this one row (debugging)")
    p.add_argument("--json", type=Path, help="write the result record here")
    p.add_argument("--dry-run", action="store_true", help="print the commands; run none")
    p.add_argument("--registry", type=Path, default=gp.REGISTRY, help=argparse.SUPPRESS)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    try:
        groups = gp.plan(gp.load(args.registry), args.surface, args.cls, args.only,
                         args.entry, args.phase)
    except gp.PlanError as exc:
        print(f"run_gates: {exc}", file=sys.stderr)
        return 2
    record = run(groups, args.surface, args.dry_run)
    for line in record.summary(args.cls):
        print(line)
    if args.json:
        record.write(args.json, args.cls, args.entry)
    return 1 if record.blocked else 0


if __name__ == "__main__":
    sys.exit(main())
