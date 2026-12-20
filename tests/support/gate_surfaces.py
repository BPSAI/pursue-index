"""Read the entries of each ship-path surface, from the files that define them.

Each parser takes the file's path, so a test can feed it a fixture:

* ``ship_ready_entries``: the ``ship-ready`` prerequisites in a Makefile, plus
  ``recipe`` when the target has a recipe of its own;
* ``release_gate_entries``: each named step of ``release-gate.yml``, by its
  label (the text before `` — ``, or the whole name);
* ``web_test_scripts``: the ``test:*`` scripts of ``web/package.json``;
* ``autopilot_entries``: the autopilot's ``STEP_NAMES`` table, read without
  importing the module.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import yaml

__all__ = ["autopilot_entries", "release_gate_entries", "ship_ready_entries",
           "web_test_scripts"]

RECIPE = "recipe"
_LABEL_SEP = " — "


def ship_ready_entries(makefile: Path) -> list[str]:
    """The ``ship-ready`` prerequisites in order, then ``recipe`` if it has one."""
    lines = Path(makefile).read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        if line.startswith("ship-ready:"):
            entries = line.split(":", 1)[1].split()
            if i + 1 < len(lines) and lines[i + 1].startswith("\t"):
                entries.append(RECIPE)
            return entries
    raise ValueError(f"{makefile}: no ship-ready target")


def release_gate_entries(workflow: Path) -> list[str]:
    """The label of every named step, in every job of the workflow."""
    data = yaml.safe_load(Path(workflow).read_text(encoding="utf-8"))
    entries = []
    for job in (data.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            if "run" in step and not step.get("name"):
                raise ValueError(f"{workflow}: a run step has no name: {step['run'][:60]!r}")
            if step.get("name"):
                entries.append(str(step["name"]).split(_LABEL_SEP, 1)[0].strip())
    return entries


def web_test_scripts(package_json: Path) -> list[str]:
    """Every ``test:*`` script name (the bare ``test`` aggregate is not one)."""
    scripts = json.loads(Path(package_json).read_text(encoding="utf-8")).get("scripts") or {}
    return [name for name in scripts if name.startswith("test:")]


def autopilot_entries(steps_py: Path) -> list[str]:
    """The literal ``STEP_NAMES`` tuple of the autopilot's steps module."""
    tree = ast.parse(Path(steps_py).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        target = node.target if isinstance(node, ast.AnnAssign) else (
            node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else None)
        if isinstance(target, ast.Name) and target.id == "STEP_NAMES" and node.value is not None:
            return [str(v) for v in ast.literal_eval(node.value)]
    raise ValueError(f"{steps_py}: no STEP_NAMES table")
