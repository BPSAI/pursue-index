"""Plan the issue for a changed sha on a published card. A pure library: no I/O.

The caller supplies the existing-issue lookup and does any filing, commenting or printing.
The text names the card id, both shas and the fetch time, and nothing else. One issue is
kept per ``(card_id, pre_sha, post_sha)``; a repeat comments on the open one.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

LABEL = "bytes-changed"

Lookup = Callable[[str], Mapping[str, Any] | None]


@dataclass(frozen=True)
class NoticePlan:
    action: str  # file | comment | skip-closed | ignore
    key: tuple[str, str, str]
    title: str
    body: str
    issue: int | None = None


def dedupe_key(card_id: str, pre_sha: str, post_sha: str) -> tuple[str, str, str]:
    return (card_id, pre_sha, post_sha)


def issue_title(card_id: str, pre_sha: str, post_sha: str) -> str:
    return f"Bytes changed: {card_id} {pre_sha} -> {post_sha}"


def issue_body(card_id: str, pre_sha: str, post_sha: str, observed_at: str) -> str:
    return (
        f"* card: `{card_id}`\n"
        f"* previous sha: `{pre_sha}`\n"
        f"* new sha: `{post_sha}`\n"
        f"* fetched at: `{observed_at}`\n"
    )


def plan_notice(card_id: str, pre_sha: str, post_sha: str, observed_at: str,
                lookup: Lookup) -> NoticePlan:
    """Decide file, comment, skip-closed or ignore.

    ``lookup(title)`` returns the caller's issue with exactly that title (keys ``number``
    and ``state``) or ``None``. Equal shas are ignored without calling it.
    """
    key = dedupe_key(card_id, pre_sha, post_sha)
    title = issue_title(*key)
    body = issue_body(*key, observed_at)
    if pre_sha == post_sha:
        return NoticePlan("ignore", key, title, body)
    found = lookup(title)
    if found is None:
        return NoticePlan("file", key, title, body)
    number = found.get("number")
    issue = int(number) if number is not None else None
    if str(found.get("state", "")).upper() != "OPEN":
        return NoticePlan("skip-closed", key, title, body, issue)
    return NoticePlan("comment", key, title, body, issue)
