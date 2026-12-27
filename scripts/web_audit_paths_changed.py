"""Print how the web-audit job must run for the changed paths.

Prints ``false`` (nothing audited changed: skip), ``warn`` (an audited path
changed but no manifest, lockfile or gate input did: run the audit, advisories
are reported, the check stays green) or ``true`` (run the audit as blocking).
``false`` and ``true`` are the historical boolean contract, kept on purpose:
the workflow reads this file from the BASE branch, so the first pull request
after a change meets the other generation of the file. See ``classify``.

Reads changed paths on stdin: NUL-separated (``git -c core.quotePath=false
diff --name-only -z``, the form the workflow uses) or one per line. Used by
``.github/workflows/web-audit.yml``, which must report on every pull request
because branch protection requires it (a ``paths:`` filter would leave the
check unreported and the PR blocked), but only needs to run npm audit when
the web app, the Worker, the gate or the Node pin changed.

Fails safe: empty input (no diff could be computed) prints ``true``, and so
does any C-quoted path. Blocking paths are the package manifests and lockfiles
of web/ and worker/, plus everything that changes what the gate decides (the
gate, its helpers, its exemption allowlist web/audit-build-only.json, this
file, the workflow, the Node pin, any .npmrc). Any
other audited path (web/src/data, pages, worker code) only warns.

The workflow runs the BASE branch's copy of this file, so a pull request
cannot edit it to skip its own audit.
"""

from __future__ import annotations

import re
import sys

AUDITED_PREFIXES = ("web/", "worker/")
AUDITED_FILES = {
    "scripts/web_audit_gate.py",
    "scripts/web_audit_paths_changed.py",
    ".github/workflows/web-audit.yml",
    ".node-version",
    ".npmrc",
}


# The gate loads its helper modules from beside itself, so an edit to any of
# them changes the gate's decision. The rule here is deliberately broad: ANY
# scripts/_web_audit_*.py counts, whatever its name. The workflow's base-copy
# loop is narrower ([a-z0-9_]+); a test keeps this set a superset of that one,
# so a helper the workflow does not copy is still audited, never skipped.
HELPER_RE = re.compile(r"scripts/_web_audit_[^/]*\.py")


def is_npmrc(path: str) -> bool:
    """One rule for ``.npmrc``: by basename, at any depth (if in doubt, audit)."""
    return path.rsplit("/", 1)[-1] == ".npmrc"


def is_helper(path: str) -> bool:
    return HELPER_RE.fullmatch(path) is not None


BLOCKING_FILES = {
    "web/package.json",
    "web/package-lock.json",
    "worker/package.json",
    "worker/package-lock.json",
    "web/.nvmrc",
    # The gate's advisory-exemption allowlist, read from base by the workflow.
    "web/audit-build-only.json",
}


def is_blocking(path: str) -> bool:
    return (
        path.startswith('"')
        or path in BLOCKING_FILES
        or path in AUDITED_FILES
        or is_helper(path)
        or is_npmrc(path)
    )


def classify(path: str) -> str:
    """``block``, ``warn`` or ``none`` for one changed path."""
    if is_blocking(path):
        return "block"
    return "warn" if needs_audit(path) else "none"


def needs_audit(path: str) -> bool:
    if path.startswith('"'):
        return True
    if is_helper(path) or is_npmrc(path):
        return True
    return path.startswith(AUDITED_PREFIXES) or path in AUDITED_FILES


def main() -> int:
    # Raw bytes, decoded leniently: an undecodable name must never crash this.
    data = sys.stdin.buffer.read().decode("utf-8", errors="surrogateescape")
    parts = data.split("\0") if "\0" in data else data.splitlines()
    paths = [p.strip() for p in parts if p.strip()]
    print(verdict(paths))
    return 0


def verdict(paths: list[str]) -> str:
    """Strongest class over all paths, in the ``true``/``warn``/``false`` words."""
    if not paths:
        return "true"
    classes = {classify(p) for p in paths}
    if "block" in classes:
        return "true"
    return "warn" if "warn" in classes else "false"


if __name__ == "__main__":
    sys.exit(main())
