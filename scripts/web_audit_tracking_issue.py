"""Open or update the one tracking issue for web-audit advisories on main.

Run by the ``track`` job of ``.github/workflows/web-audit.yml`` when a
scheduled or manual audit warns. The issue goes in a PRIVATE repository
(``--repo``), never this one. The decision and the body are pure functions
(``plan_action``, ``build_issue_body``); ``main`` only shells out to ``gh``
with list arguments and a body file, never through a shell.

Environment: ``GH_TOKEN`` (the issue token), ``ADVISORIES`` (the gate output),
``RUN_URL`` (the workflow run).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

TITLE = "web-audit: npm advisories reported on main"
MAX_ADVISORY_CHARS = 20_000
REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def build_issue_body(advisories: str, run_url: str) -> str:
    """Issue body: the advisory text in one code fence, plus the run link."""
    text = advisories.strip().replace("```", "'''")
    if len(text) > MAX_ADVISORY_CHARS:
        text = text[:MAX_ADVISORY_CHARS] + "\n... (truncated; see the run)"
    return (
        "The npm advisory audit reported advisories on main. The check stays "
        "green on a warning; this issue is the visible record. It is updated "
        "on each reporting run and can be closed once the advisories clear.\n\n"
        f"Run: {run_url}\n\n```\n{text}\n```\n"
    )


def plan_action(open_issues: list[dict]) -> tuple[str, int | None]:
    """``("create", None)`` or ``("update", number)``: one open issue, ever."""
    numbers = [i["number"] for i in open_issues if i.get("title") == TITLE]
    return ("update", min(numbers)) if numbers else ("create", None)


def check_target(repo: str, current_repo: str) -> str | None:
    """A reason to refuse ``repo``, or None. Never the public (current) repo."""
    if not REPO_RE.fullmatch(repo):
        return f"target {repo!r} is not of the form owner/name"
    if repo.lower() == current_repo.lower():
        return "target is this public repository; the issue must go in a private one"
    return None


def _gh(*args: str) -> str:
    done = subprocess.run(["gh", *args], capture_output=True, text=True, check=True)
    return done.stdout


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--current-repo", required=True)
    args = ap.parse_args(argv)
    problem = check_target(args.repo, args.current_repo)
    if problem:
        print(f"refusing to file: {problem}", file=sys.stderr)
        return 2
    run_url = os.environ.get("RUN_URL")
    if not run_url:
        print("refusing to file: RUN_URL is not set", file=sys.stderr)
        return 2
    body = build_issue_body(os.environ.get("ADVISORIES", ""), run_url)
    listing = _gh(
        "issue", "list", "--repo", args.repo, "--state", "open",
        "--search", f'"{TITLE}" in:title', "--json", "number,title",
    )  # fmt: skip
    action, number = plan_action(json.loads(listing))
    with tempfile.NamedTemporaryFile("w", suffix=".md") as f:
        f.write(body)
        f.flush()
        if action == "update":
            _gh("issue", "edit", str(number), "--repo", args.repo, "--body-file", f.name)
        else:
            _gh("issue", "create", "--repo", args.repo, "--title", TITLE, "--body-file", f.name)
    print(f"tracking issue: {action}{'' if number is None else f' #{number}'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
