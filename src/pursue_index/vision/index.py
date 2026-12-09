"""The observations index — the list consumers enumerate.

``embed.image_observations.load_observation_text`` reads the card_ids from
``index.json`` and then each card's ``<card_id>.json`` sidecar, so a sidecar
that is on disk but unlisted carries no text into the search payload or the
embed vectors. A run therefore registers each card it commits, which is what
keeps "the stage reports this card covered" and "a reader can retrieve this
card's text" the same statement.

Registration is additive and order-preserving: existing ids keep their place,
new ids append, and every other key of the index is left exactly as it was.

Videos have their own list. Every card in ``card_ids`` must be in the review
record (``data/vision-review-record.json``) before it is published; the record
covers no videos.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from pursue_index.vision.sidecar import ObservationsWriteError, UnreadableObservationsError
from pursue_index.vision.supersede import write_atomic

# Written beside ``video_card_ids``: what the index says about ``card_ids``,
# including that they were reviewed, is not true of a video.
VIDEO_POLICY = (
    "Cards in video_card_ids are videos described from sampled keyframes: "
    "machine-written, not yet reviewed. data/vision-review-record.json does not "
    "cover them, and quarantine_policy is about card_ids only."
)


class ObservationsIndex(BaseModel):
    """What every index must hold. ``card_ids`` may be empty but not absent."""

    model_config = ConfigDict(extra="allow")

    schema_version: int
    card_ids: list[str]
    video_card_ids: list[str] = []


def _read_index(index_path: Path) -> dict[str, Any]:
    """The existing index, or a fresh one when there is none.

    A damaged index, or one without the required keys, is refused rather than
    started over: that would unlist every card it named.
    """
    if not index_path.exists():
        return {"schema_version": 1, "card_ids": []}
    try:
        data: dict[str, Any] = json.loads(index_path.read_text(encoding="utf-8"))
        ObservationsIndex.model_validate(data)
    except (OSError, ValueError) as exc:  # JSON, UTF-8 and schema errors are ValueErrors
        raise UnreadableObservationsError(
            f"unreadable index {index_path}: {exc}. Restore it, then run again."
        ) from exc
    return data


def register_cards(
    index_path: Path, card_ids: Iterable[str], *, video: bool = False
) -> list[str]:
    """List ``card_ids`` in the index at ``index_path``; return the full list.

    Videos go in ``video_card_ids``, with a note that they are unreviewed, and
    everything else in ``card_ids``. Ids already listed keep their position and
    are not repeated, so calling this after every page converges rather than
    growing. ``card_count`` is restated from ``card_ids`` so the two never
    disagree. The file is replaced atomically, and only when something in it
    changes; a failure to write it raises ``ObservationsWriteError``.
    """
    index = _read_index(index_path)
    key = "video_card_ids" if video else "card_ids"
    listed = list(dict.fromkeys([*index.get(key, []), *card_ids]))
    updated = {**index, key: listed}
    updated["card_count"] = len(updated["card_ids"])
    if video:
        updated["video_policy"] = VIDEO_POLICY
    if listed and updated != index:
        try:
            index_path.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(index_path, updated)
        except OSError as exc:
            raise ObservationsWriteError(index_path, exc) from exc
    return listed
