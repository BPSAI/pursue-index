"""The llms.txt `/altered` bullet: its reviewed scope, computed from the same
data the `/altered` page renders (byte history + verdict bundle)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from pursue_index.geo.llms import SITE_ORIGIN

_ALTERED_BULLET_RE = re.compile(
    r"^- \[Altered\]\(https://pursueindex\.com/altered\):.*$", re.MULTILINE
)
_ALTERED_LEAD = "Cards where upstream re-published bytes under the same identifier."
_ALTERED_TAIL = "Bytes-changed receipts remain on each card page."


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def altered_index_line(
    byte_history: Mapping[str, Any], verdicts: Mapping[str, Mapping[str, Any]]
) -> str:
    """The llms.txt `/altered` bullet, with the reviewed scope computed from data.

    Same inputs as the `/altered` page: every card in the byte history is
    listed; a card counts as reviewed when it carries a verdict category, and
    as a content edit when that category is `content_change`.
    """
    listed = len(byte_history)
    categories = [(verdicts.get(card_id) or {}).get("category") for card_id in byte_history]
    reviewed = [c for c in categories if c]
    edits = sum(1 for c in reviewed if c == "content_change")
    scope = f"{_plural(edits, 'content edit', 'content edits')} among the {len(reviewed)} reviewed"
    pending = listed - len(reviewed)
    if pending:
        scope += f"; {pending} not yet reviewed"
    return (
        f"- [Altered]({SITE_ORIGIN}/altered): {_ALTERED_LEAD} Review found {scope}. {_ALTERED_TAIL}"
    )


def sync_altered_line(
    document: str,
    byte_history: Mapping[str, Any],
    verdicts: Mapping[str, Mapping[str, Any]],
) -> str:
    """Rewrite the `/altered` bullet in place; a document without one is unchanged."""
    line = altered_index_line(byte_history, verdicts)
    return _ALTERED_BULLET_RE.sub(lambda _m: line, document, count=1)
