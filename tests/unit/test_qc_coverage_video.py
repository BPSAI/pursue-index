"""A VID card with vision text counts as ``unverified_vision``, not ``no_text``."""

from __future__ import annotations

from pursue_index.clean.qc.coverage import classify_cards
from pursue_index.embed.image_observations import OBSERVATIONS_HEADER

TEXT = f"{OBSERVATIONS_HEADER}, claude-opus-4-8]]\n\nVideo clip described from 4 of 4 frames."


def _classify(kinds: list[str], *, described: bool, listed: bool) -> str:
    manifest = {"cards": [{"card_id": "c", "asset_type": k} for k in kinds]}
    pages = [{"card_id": "c", "page": 1, "text": TEXT}] if described else []
    observations = {"card_ids": ["c"] if listed else []}
    lookup = {("c", 1): TEXT} if described else {}
    return classify_cards(manifest, {"cards": []}, pages, observations, lookup)["c"]


def test_a_described_video_is_unverified_vision() -> None:
    assert _classify(["VID"], described=True, listed=True) == "unverified_vision"
    assert _classify(["VID", "VID"], described=True, listed=True) == "unverified_vision"


def test_an_undescribed_video_still_has_no_text() -> None:
    assert _classify(["VID"], described=False, listed=False) == "no_text"


def test_a_listed_video_without_a_readable_sidecar_is_not_described() -> None:
    assert _classify(["VID"], described=False, listed=True) == "unverified_other"


def test_a_described_page_of_a_document_does_not_speak_for_its_video() -> None:
    """The description there is of a PDF page; the document is still unjudged."""
    assert _classify(["PDF", "VID"], described=True, listed=True) == "unverified_other"
