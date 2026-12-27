"""Read each ship-path surface from the files that define it.

Each parser takes the file's path, so a test can feed it a fixture:

* ``make_target``: a Makefile target's prerequisites and recipe lines, from
  every rule that names it (a target may list prerequisites on one rule and
  its recipe on another), optionally evaluating the conditionals on given
  variables;
* ``release_gate_steps``: every step of ``release-gate.yml``, each with its
  label (the text before the first em dash, en dash or hyphen set off by
  spaces, or the whole name). A step with no name is refused, ``uses:``
  steps included;
* ``runner_calls``: the ``scripts/run_gates.py --surface S --class C``
  invocations in a command;
* ``web_test_scripts``: the ``test:*`` scripts of ``web/package.json``;
* ``autopilot_entries``: the autopilot's ``STEP_NAMES`` table, read without
  importing the module.
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

__all__ = ["Step", "autopilot_entries", "make_target", "release_gate_steps",
           "runner_calls", "runner_phased_calls", "web_test_scripts"]

_LABEL_SEP = re.compile(r"\s+[\u2014\u2013-]\s+")  # em dash, en dash, hyphen
_EMPTY_TEST = re.compile(r"^(ifeq|ifneq)\s*\(\$\((\w+)\),\s*\)$")
_RUNNER = re.compile(r"scripts/run_gates\.py\s+--surface\s+([\w-]+)\s+--class\s+([\w-]+)"
                     r"(?:\s+--phase\s+([\w-]+))?")


@dataclass(frozen=True)
class Step:
    label: str
    name: str
    run: str
    uses: str
    continue_on_error: bool
    has_if: bool = False


def _test(word: str, defined: Mapping[str, str]) -> bool | None:
    """The value of one ``if...`` line under ``defined``; None when unknown."""
    m = _EMPTY_TEST.match(word)
    if not m or m.group(2) not in defined:
        return None
    return (defined[m.group(2)] == "") == (m.group(1) == "ifeq")


def _active_lines(lines: list[str], defined: Mapping[str, str]) -> list[str]:
    """Blank out lines in an ``ifeq``/``ifneq ($(VAR),)`` branch that ``defined``
    switches off. Any other conditional keeps both branches. A chained
    ``else ifeq``/``else ifneq`` is a branch of the same conditional: it is on
    only when no earlier branch is, and unknown when an earlier one is unknown."""
    # Per open conditional: [this branch (None = unknown), an earlier branch is
    # on, an earlier branch is unknown].
    stack: list[list[bool | None]] = []
    out = []
    for line in lines:
        word = "" if line.startswith("\t") else line.strip()
        if word.startswith(("ifeq", "ifneq", "ifdef", "ifndef")):
            on = _test(word, defined)
            stack.append([on, on is True, on is None])
        elif (word == "else" or re.match(r"else\s+if(eq|neq|def|ndef)\b", word)) and stack:
            frame = stack[-1]
            on = True if word == "else" else _test(word.split(None, 1)[1], defined)
            if frame[1]:
                frame[0] = False
            elif frame[2]:
                frame[0] = None
            else:
                frame[0] = on
            frame[1] = frame[1] or frame[0] is True
            frame[2] = frame[2] or frame[0] is None
        elif word == "endif" and stack:
            stack.pop()
        else:
            out.append(line if all(f[0] is not False for f in stack) else "")
            continue
        out.append("")
    return out


def make_target(makefile: Path, target: str, defined: Mapping[str, str] | None = None
                ) -> tuple[list[str], list[str]]:
    """``target``'s prerequisites (all its rules) and recipe lines, tab stripped.

    With ``defined``, a conditional on one of its variables is evaluated."""
    lines = Path(makefile).read_text(encoding="utf-8").splitlines()
    lines = _active_lines(lines, defined) if defined else lines
    rule = re.compile(rf"^{re.escape(target)}\s*:(?!=)(.*)$")
    prereqs: list[str] = []
    recipe: list[str] = []
    found = False
    for i, line in enumerate(lines):
        m = rule.match(line)
        if not m:
            continue
        found = True
        prereqs += m.group(1).split("#", 1)[0].split()
        for body in lines[i + 1:]:
            if not body.strip() or body.startswith("#"):
                continue  # make ignores blank and comment lines among recipe lines
            if not body.startswith("\t"):
                break
            recipe.append(body[1:])
    if not found:
        raise ValueError(f"{makefile}: no {target} target")
    return prereqs, recipe


def release_gate_steps(workflow: Path) -> list[Step]:
    """Every step, in every job of the workflow; a step with no name is refused."""
    data = yaml.safe_load(Path(workflow).read_text(encoding="utf-8"))
    steps = []
    for job in (data.get("jobs") or {}).values():
        for step in job.get("steps") or []:
            name = str(step.get("name") or "")
            if not name:
                what = step.get("run") or step.get("uses") or step
                raise ValueError(f"{workflow}: a step has no name: {str(what)[:60]!r}")
            steps.append(Step(label=_LABEL_SEP.split(name, 1)[0].strip(), name=name,
                              run=str(step.get("run") or ""), uses=str(step.get("uses") or ""),
                              continue_on_error=step.get("continue-on-error") is True,
                              has_if="if" in step))
    return steps


def runner_calls(command: str) -> list[tuple[str, str]]:
    """``(surface, class)`` for each ``run_gates.py`` call in ``command``."""
    return [(m.group(1), m.group(2)) for m in _RUNNER.finditer(command)]


def runner_phased_calls(command: str) -> list[tuple[str, str, str | None]]:
    """``(surface, class, phase)`` for each ``run_gates.py`` call; phase is None if absent."""
    return [(m.group(1), m.group(2), m.group(3)) for m in _RUNNER.finditer(command)]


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
