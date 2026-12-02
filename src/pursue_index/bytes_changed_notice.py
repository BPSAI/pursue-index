"""Operator-visible notice for a changed sha on a published card."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from typing import Any, Callable

LABEL = "bytes-changed"


class NoticeError(RuntimeError):
    pass


@dataclass(frozen=True)
class NoticeResult:
    action: str
    issue: int | None = None


def issue_title(card_id: str, pre_sha: str, post_sha: str) -> str:
    return ""


def issue_body(card_id: str, pre_sha: str, post_sha: str, observed_at: str) -> str:
    return ""


def warning_line(card_id: str, pre_sha: str, post_sha: str, observed_at: str) -> str:
    return ""


def emit_bytes_changed_notice(card_id: str, pre_sha: str, post_sha: str, observed_at: str,
                              source: str, *, run: Callable[[list[str]], Any] | None = None) -> NoticeResult:
    return NoticeResult("ignored")
