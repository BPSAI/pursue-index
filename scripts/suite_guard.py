"""Fail when a change set edits the test suite's own workflow, its classifier or this guard.

Usage::

    suite_guard.py --changed-files <list-file> --labels <comma-separated labels>
                   --repo <owner/name> --pr <number> [--gh <gh binary>]

``<list-file>`` holds one changed path per line, so every path is read as a path
whatever it looks like. The files below decide whether the test suite runs. A pull
request that changes any of them needs the ``suite-change-approved`` label, and the
label counts only when the account that most recently applied it is a human user
with admin permission on the repository:

* the PR's label events are read through the API on every run, and the latest
  ``labeled`` event for the label decides, so a removal and re-application by
  another account is judged by that account;
* an App or bot account (type ``Bot``, or a login ending in ``[bot]``) is refused;
* a user account without ``admin`` permission is refused;
* the label present with no matching event, or events or permission that can't be
  read, is refused.

Limit: this tells a human account from an App or bot account. It cannot tell the
person who owns an admin account from an automated session acting through that
same account's credentials. Separating those needs the approval to be bound to a
hardware key held by the person, which is separate work.

Exit status: 0 when the change set is unrelated or the label is accepted, 1 when it
is refused, 2 when the change list can't be read.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

PROTECTED = frozenset({
    ".github/workflows/tests.yml",
    "scripts/ci_code_paths_changed.py",
    ".github/workflows/suite-guard.yml",
    "scripts/suite_guard.py",
})
APPROVAL_LABEL = "suite-change-approved"
GH_TIMEOUT_S = 60
EVENTS_JQ = ('.[] | select(.event == "labeled" or .event == "unlabeled") '
             '| {event, label: .label.name, login: .actor.login, type: .actor.type}')


class UnreadableError(RuntimeError):
    """The label events or a permission could not be read."""


def _gh_api(gh: str, args: list[str]) -> str:
    try:
        res = subprocess.run([gh, "api", *args], capture_output=True, text=True,
                             check=False, timeout=GH_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError) as exc:
        raise UnreadableError(str(exc)) from exc
    if res.returncode != 0:
        raise UnreadableError(f"gh api {args[-1] if args else ''} failed (exit {res.returncode})")
    return res.stdout


def label_events(gh: str, repo: str, pr: str) -> list[dict]:
    out = _gh_api(gh, ["--paginate", f"repos/{repo}/issues/{pr}/events", "--jq", EVENTS_JQ])
    try:
        return [json.loads(line) for line in out.splitlines() if line.strip()]
    except json.JSONDecodeError as exc:
        raise UnreadableError("label events are not JSON") from exc


def permission(gh: str, repo: str, login: str) -> str:
    return _gh_api(gh, [f"repos/{repo}/collaborators/{login}/permission",
                        "--jq", ".permission"]).strip()


def latest_applier(events: list[dict]) -> dict | None:
    """The event that applied the label still in place, or None when none did."""
    current = None
    for event in events:
        if event.get("label") != APPROVAL_LABEL:
            continue
        current = event if event.get("event") == "labeled" else None
    return current


def is_bot(event: dict) -> bool:
    return event.get("type") != "User" or str(event.get("login", "")).endswith("[bot]")


def label_accepted(gh: str, repo: str, pr: str) -> tuple[bool, str]:
    try:
        applied = latest_applier(label_events(gh, repo, pr))
        if applied is None:
            return False, "no event shows who applied the label"
        login = str(applied.get("login") or "")
        if not login or is_bot(applied):
            return False, f"the label was applied by an App or bot account ({login or 'unknown'})"
        level = permission(gh, repo, login)
    except UnreadableError as exc:
        return False, f"who applied the label could not be read: {exc}"
    if level != "admin":
        return False, f"the label was applied by {login}, who does not have admin permission"
    return True, f"the label was applied by {login} (admin)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--changed-files", type=Path, required=True)
    parser.add_argument("--labels", default="")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True)
    parser.add_argument("--gh", default="gh")
    args = parser.parse_args(argv)
    try:
        files = set(args.changed_files.read_text().splitlines())
    except OSError as exc:
        print(f"Cannot read the change list: {exc}")
        return 2
    touched = sorted(files & PROTECTED)
    if not touched:
        return 0
    labels = {label.strip() for label in args.labels.split(",")}
    if APPROVAL_LABEL not in labels:
        print(f"Changes to {', '.join(touched)} need the '{APPROVAL_LABEL}' label.")
        return 1
    accepted, why = label_accepted(args.gh, args.repo, args.pr)
    print(f"Changes to {', '.join(touched)}: {why}.")
    return 0 if accepted else 1


if __name__ == "__main__":
    sys.exit(main())
