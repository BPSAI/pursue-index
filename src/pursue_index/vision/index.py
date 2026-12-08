"""The observations index — the list consumers enumerate.

``embed.image_observations.load_observation_text`` reads the card_ids from
``index.json`` and then each card's ``<card_id>.json`` sidecar, so a sidecar
that is on disk but unlisted carries no text into the search payload or the
embed vectors. A run therefore registers each card it commits, which is what
keeps "the stage reports this card covered" and "a reader can retrieve this
card's text" the same statement.

Registration is additive and order-preserving: existing ids keep their place,
new ids append, and every other key of the index is left exactly as it was.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pursue_index.vision.sidecar import UnreadableObservationsError
from pursue_index.vision.supersede import write_atomic


def _read_index(index_path: Path) -> dict[str, Any]:
    """The existing index, or a fresh one when there is none.

    A damaged index is refused rather than started over: that would unlist
    every card it named.
    """
    if not index_path.exists():
        return {"schema_version": 1, "card_ids": []}
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UnreadableObservationsError(
            f"unreadable index {index_path}: {exc}. Restore it, then run again."
        ) from exc
    if not isinstance(data, dict):
        raise UnreadableObservationsError(
            f"unreadable index {index_path}: not a JSON object. Restore it, then run again."
        )
    return data


def register_cards(index_path: Path, card_ids: Iterable[str]) -> list[str]:
    """List ``card_ids`` in the index at ``index_path``; return the full list.

    Ids already listed keep their position and are not repeated, so calling
    this after every page converges rather than growing. ``card_count`` is
    restated from the list so the two never disagree. The file is replaced
    atomically, and only when something in it changes.
    """
    index = _read_index(index_path)
    listed = list(dict.fromkeys([*(str(c) for c in index.get("card_ids", [])), *card_ids]))
    updated = {**index, "card_ids": listed, "card_count": len(listed)}
    if listed and updated != index:
        index_path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(index_path, updated)
    return listed
