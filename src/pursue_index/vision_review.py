"""What the Operator's review of the image descriptions covers.

Reads ``data/vision-review-record.json``: which cards' descriptions the review
covers, and which of those have an exception. Both the published
text and the QC status follow the record, so neither holds its own card list.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from pursue_index.page_text import RETICLE_EXCEPTION
from pursue_index.paths import repo_root

__all__ = ["exceptions_by_card", "load_review_record", "reviewed_cards"]

# An exception's subject in the record -> the sentence published for it.
_PUBLISHED_WORDING = {"reticle positions": RETICLE_EXCEPTION}


def load_review_record() -> dict[str, Any]:
    """The parsed record. A missing or malformed one raises: without it a
    build would publish unconfirmed readings with nothing saying so."""
    path = repo_root() / "data" / "vision-review-record.json"
    return json.loads(path.read_text(encoding="utf-8"))


def reviewed_cards(record: Mapping[str, Any]) -> set[str]:
    """Cards whose descriptions the review covers, excepted ones included."""
    return {card_id for review in record["reviews"] for card_id in review["card_ids"]}


def exceptions_by_card(record: Mapping[str, Any]) -> dict[str, str]:
    """``{card_id: sentence to publish}`` for every card with an exception.

    Raises ``ValueError`` for a subject with no published wording, so a new
    kind of exception cannot be recorded and then silently left out.
    """
    out: dict[str, str] = {}
    for review in record["reviews"]:
        for exception in review["exceptions"]:
            subject = exception["subject"]
            if subject not in _PUBLISHED_WORDING:
                raise ValueError(f"vision review exception {subject!r} has no published wording")
            out.update(dict.fromkeys(exception["card_ids"], _PUBLISHED_WORDING[subject]))
    return out
