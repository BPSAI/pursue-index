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
from tests.support.gate_surfaces import Step, runner_calls, runner_phased_calls

__all__ = ["BACKUP_TOKENS", "EXEMPT_ROWS", "SUBSET_ROW", "backup_read_violations", "release_gate_problems",
           "runs_a_check", "ship_ready_problems", "stale_bindings", "stale_scripts",
           "stale_unruled", "undeclared_entries", "undeclared_scripts"]

# Names a blocking row may not read: backup-archive state (D-100 item 12).
BACKUP_TOKENS = ("asset-bytes-registry.jsonl", "BACKUP_R2_", "r2-mirror",
                 "PURSUE_STRICT_INVARIANTS")
# Rows allowed to carry an ``exempt:``: their registry read is a byte-sha comparison, not
# backup state. An explicit list, so a row cannot excuse itself by copying prose.
EXEMPT_ROWS: frozenset[str] = frozenset({"ocr-input-freshness", "scope-preview",
                                         "dry-run-scope"})
# The byte-history subset-of-manifest row: blocking, and its reads are exactly these.
SUBSET_ROW = ("byte-history-in-manifest", ("manifest", "byte-history"))
_EXEMPT_DECISION = re.compile(r"^D-100-E7 row \d+\b")
_WHERE = "has no row in gates/checks.yaml"
# How a check starts: a surface step outside the runner may not start one.
_CHECK_START = ("pytest", "python -m pytest", "npm test", "npm run", "node --test", "make ")
_SEGMENTS = re.compile(r"&&|\|\||[;|\n]")
_CD_OR_ENV = re.compile(r"^(?:cd \S+ && |[A-Z_]+=\S* )+")
_ENV = re.compile(r"^(?:[A-Z_]+=\S*\s+)+")
_WEB_SCRIPT = re.compile(r"npm run (test:[\w:-]+)")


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


def stale_scripts(registry: Registry, scripts: Iterable[str]) -> list[str]:
    """Rows whose ``cmd`` runs a ``test:*`` script that ``web/package.json`` lacks."""
    present = set(scripts)
    return [f"row {r.id!r} runs web script {s!r}, which web/package.json does not define"
            for r in registry.rows for s in _WEB_SCRIPT.findall(r.cmd) if s not in present]


def runs_a_check(registry: Registry, command: str) -> bool:
    """Whether ``command`` runs a registry row's command, or anything check-shaped."""
    cores = {_CD_OR_ENV.sub("", r.cmd) for r in registry.rows}
    if any(c in command for c in cores):
        return True
    for seg in _SEGMENTS.split(command):
        seg = _ENV.sub("", seg.strip())
        if seg.startswith(_CHECK_START) or "scripts/" in seg:
            return True
    return False


def ship_ready_problems(registry: Registry, prereqs: list[str], recipe: list[str]) -> list[str]:
    """``ship-ready`` runs the ship-env guard, then the runner, and no check of its own."""
    out = [f"ship-ready runs {p!r} outside the runner" for p in prereqs if p != "ship-env"]
    guard = next((r for r in registry.rows if r.id == "ship-env"), None)
    if "ship-env" not in prereqs or not guard or guard.cls != "block" \
            or "ship-ready" not in guard.surfaces:
        out.append("ship-ready must first run ship-env, a block row on ship-ready")
    calls = [c for line in recipe for c in runner_calls(line)]
    if calls != [("ship-ready", "all")]:
        out.append(f"ship-ready must call the runner once, for all classes: got {calls}")
    for line in recipe:
        bare = line.lstrip("@+- ")
        if runner_calls(line) or bare.startswith(("#", "echo")):
            continue
        if runs_a_check(registry, line):
            out.append(f"ship-ready recipe runs a check outside the runner: {line}")
    return out


_CALLS = [("release-gate", "block", "pre-install"), ("release-gate", "block", "post-install"),
          ("release-gate", "warn", None)]


def _runner_step_problems(steps: list[Step]) -> list[str]:
    calls = [(c, s) for s in steps for c in runner_phased_calls(s.run)]
    if [c for c, _ in calls] != _CALLS:
        return ["release-gate must call the runner for block (pre-install), then block "
                f"(post-install), then warn: got {[c for c, _ in calls]}"]
    (_, pre), (_, post), (_, warn) = calls
    out = ["release-gate block step must not continue on error"
           for s in (pre, post) if s.continue_on_error]
    if pre.has_if:
        out.append("release-gate pre-install block step must not have an if:")
    installs = [i for i, s in enumerate(steps) if "npm ci" in s.run]
    if not installs or steps.index(pre) > min(installs):
        out.append("release-gate pre-install block step must come before every npm ci step")
    return out + ([] if warn.continue_on_error else [
        "release-gate warn step must set continue-on-error: true"])


def release_gate_problems(registry: Registry, steps: list[Step]) -> list[str]:
    """Three runner steps (block pre-install, block post-install, warn); every other step is setup that checks nothing."""
    out = _runner_step_problems(steps)
    setup = {s.entry for s in registry.setup if s.surface == "release-gate"}
    labels = set()
    for step in steps:
        if runner_calls(step.run):
            continue
        labels.add(step.label)
        if step.label not in setup:
            out.append(f"release-gate step {step.label!r} is neither a runner step "
                       "nor declared setup")
        elif runs_a_check(registry, step.run):
            out.append(f"release-gate setup step {step.label!r} runs a check: "
                       f"{step.run.strip()}")
    return out + [f"release-gate setup entry {e!r} is not a step"
                  for e in sorted(setup - labels)]


def _backup_names(row: GateRow) -> list[str]:
    text = " ".join((row.cmd, *row.reads))
    return [t for t in BACKUP_TOKENS if t in text]


def _valid_exempt(row: GateRow) -> bool:
    ex = row.exempt
    return bool(row.id in EXEMPT_ROWS and ex and _EXEMPT_DECISION.match(ex["decision"])
                and ex["read"].strip())


def _excused(row: GateRow, listed: set[str]) -> bool:
    is_subset_row = (row.id, row.reads) == SUBSET_ROW
    return is_subset_row or _valid_exempt(row) or row.id in listed


def backup_read_violations(registry: Registry) -> list[str]:
    """``block`` rows whose cmd or reads name backup state, with no excuse.

    A row listed in ``unruled`` (awaiting a ruling) or ``ruled`` (its ruling
    keeps it blocking) is excused; either way it keeps its declared reads.
    """
    unruled = {u.row for u in registry.unruled} | {r.row for r in registry.ruled}
    out = []
    for row in registry.rows:
        names = _backup_names(row) if row.cls == "block" else []
        if names and not _excused(row, unruled):
            out.append(f"block row {row.id!r} reads backup state ({', '.join(names)}) "
                       "with no valid exempt")
    return out


def stale_unruled(registry: Registry) -> list[str]:
    """``unruled`` and ``ruled`` entries whose row no longer reads backup state as
    a block row: remove them. Each message names its list."""
    listed = [("unruled", u.row) for u in registry.unruled] + \
        [("ruled", r.row) for r in registry.ruled]
    return [f"{kind} row {rid!r} no longer reads backup state as a block row; remove it"
            for kind, rid in listed
            if (row := registry.row(rid)).cls != "block" or not _backup_names(row)]
