"""Same-day notice for a changed sha on a published card.

The notice names the card id, both shas and the fetch time, and nothing else. It only reports:
it never writes a verdict, a registry row or any page output. One issue is kept per
``(card_id, pre_sha, post_sha)``; a repeat comments on it instead of filing another.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

LABEL = "bytes-changed"
SOURCES = ("poll", "byte-history")
_LABEL_COLOR = "d93f0b"

Runner = Callable[[list[str]], Any]


class NoticeError(RuntimeError):
    """The issue could not be filed or commented on."""


@dataclass(frozen=True)
class NoticeResult:
    action: str  # filed | commented | already-closed | ignored
    issue: int | None = None


def issue_title(card_id: str, pre_sha: str, post_sha: str) -> str:
    return f"Bytes changed: {card_id} {pre_sha} -> {post_sha}"


def issue_body(card_id: str, pre_sha: str, post_sha: str, observed_at: str) -> str:
    return (
        f"* card: `{card_id}`\n"
        f"* previous sha: `{pre_sha}`\n"
        f"* new sha: `{post_sha}`\n"
        f"* fetched at: `{observed_at}`\n"
    )


def warning_line(card_id: str, pre_sha: str, post_sha: str, observed_at: str) -> str:
    return (f"::warning title=Bytes changed::card {card_id} sha {pre_sha} -> {post_sha} "
            f"fetched {observed_at}")


def default_runner(args: list[str]) -> subprocess.CompletedProcess[str]:
    """The workflow's own ``gh`` (its token comes from the environment)."""
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=False)


def _gh(run: Runner, args: list[str]) -> str:
    res = run(args)
    if res.returncode != 0:
        raise NoticeError(f"gh {' '.join(args[:2])} failed (exit {res.returncode})")
    return res.stdout or ""


def _find_existing(run: Runner, title: str) -> dict[str, Any] | None:
    out = _gh(run, ["issue", "list", "--label", LABEL, "--state", "all", "--search",
                    f'"{title}" in:title', "--json", "number,title,state", "--limit", "100"])
    try:
        found = json.loads(out or "[]")
    except json.JSONDecodeError as exc:
        raise NoticeError("gh issue list returned unreadable output") from exc
    return next((i for i in found if i.get("title") == title), None)


def emit_bytes_changed_notice(
    card_id: str, pre_sha: str, post_sha: str, observed_at: str,
    source: Literal["poll", "byte-history"],
    *, run: Runner | None = None,
) -> NoticeResult:
    """Print the warning and file, or comment on, the issue keyed by the triple. Idempotent.

    Equal shas are ignored. A closed issue for the triple is left closed (it was
    already handled). Raises ``NoticeError`` when ``gh`` fails, so the caller fails visibly.
    """
    if source not in SOURCES:
        raise ValueError(f"unknown source: {source!r}")
    if pre_sha == post_sha:
        return NoticeResult("ignored")
    run = run or default_runner
    print(warning_line(card_id, pre_sha, post_sha, observed_at), flush=True)
    title = issue_title(card_id, pre_sha, post_sha)
    body = issue_body(card_id, pre_sha, post_sha, observed_at)
    existing = _find_existing(run, title)
    if existing is None:
        run(["label", "create", LABEL, "--color", _LABEL_COLOR, "--force"])  # best effort
        _gh(run, ["issue", "create", "--title", title, "--label", LABEL, "--body", body])
        found = _find_existing(run, title)
        return NoticeResult("filed", found.get("number") if found else None)
    number = existing.get("number")
    if str(existing.get("state", "")).upper() != "OPEN":
        return NoticeResult("already-closed", number)
    _gh(run, ["issue", "comment", str(number), "--body", body])
    return NoticeResult("commented", number)


@dataclass(frozen=True)
class NoticePlan:
    action: str  # file | comment | skip-closed | ignore
    key: tuple[str, str, str]
    title: str
    body: str
    issue: int | None = None


def dedupe_key(card_id: str, pre_sha: str, post_sha: str) -> tuple[str, str, str]:
    return ("", "", "")  # stub


def plan_notice(card_id: str, pre_sha: str, post_sha: str, observed_at: str,
                lookup: Callable[[str], Any]) -> NoticePlan:
    return NoticePlan("ignore", ("", "", ""), "", "")  # stub
