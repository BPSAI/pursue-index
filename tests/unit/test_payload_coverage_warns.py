"""GR3.4 (D-100-E7 row 17): a derived payload missing a card warns, not blocks.

A missing embed, atlas, poster, thumbnail or image-observation entry leaves a
card unsearchable, off the map or without a picture; the site still builds and
serves the card page. So missing coverage warns, naming the count and the card
ids, and the check passes. A stale or orphaned entry in the same payload still
blocks. The card-provenance and QC-coverage payloads are held at blocking
(see ``test_payloads_held_at_blocking``).
"""

from __future__ import annotations

import warnings
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from pursue_index.scrape.types import CardMetadata, Manifest
from tests.support import payload_specs
from tests.support.payload_coverage import check_coverage, evaluate
from tests.support.payload_specs import (
    ATLAS_LAYOUT,
    CARD_PROVENANCE,
    EMBED_INDEX,
    IMAGE_OBSERVATIONS,
    MANIFEST,
    PAGES,
    QC_COVERAGE,
    THUMBS,
    VIDEO_POSTERS,
    spec_for,
)


def _card(card_id: str, asset_type: str) -> CardMetadata:
    return CardMetadata(
        card_id=card_id,
        title=card_id,
        asset_type=asset_type,
        agency="FBI",
        asset_url=f"https://media.defense.gov/{card_id}",
        asset_filename=f"{card_id}.bin",
    )


# The manifest model validates, so image-observation eligibility can read it.
_MANIFEST = Manifest(
    source_url="https://www.war.gov/uap-csv.csv",
    fetched_at=datetime.now(UTC),
    csv_sha256="0" * 64,
    cards=[_card("vid1", "VID"), _card("aud1", "AUD"), _card("pdf1", "PDF"), _card("img1", "IMG")],
).model_dump(mode="json")
_PAGES = [
    {"card_id": "pdf1", "page": 1, "text": "hello"},
    {"card_id": "img1", "page": 1, "text": "caption"},
]

# payload path -> (payload with exactly one eligible entry absent, absent id)
_MISSING_ONE: dict[str, tuple[Any, str]] = {
    EMBED_INDEX: ({"pages": [["pdf1", 1]]}, "img1:1"),
    ATLAS_LAYOUT: ({"points": [{"card_id": "pdf1", "page": 1}]}, "img1:1"),
    VIDEO_POSTERS: ({"posters": {"vid1": "vid1.jpg"}}, "aud1"),
    THUMBS: ({"thumbs": {}}, "pdf1"),
    IMAGE_OBSERVATIONS: ({"card_ids": []}, "img1"),
}


def _result(payload_path: str, payload: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setattr(payload_specs, "_vision_ocr_dir", lambda: tmp_path)
    docs = {MANIFEST: _MANIFEST, PAGES: _PAGES, payload_path: payload}
    return evaluate(spec_for(payload_path), lambda rel: docs[rel])


@pytest.mark.parametrize("payload_path", list(_MISSING_ONE))
def test_a_card_missing_from_the_payload_warns_with_its_id_and_passes(
    payload_path: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload, missing_id = _MISSING_ONE[payload_path]
    result = _result(payload_path, payload, monkeypatch, tmp_path)
    assert result.missing  # still detected, only its class changed

    with pytest.warns(UserWarning, match=r"WARN: .* lacks 1 eligible .*: " + missing_id + r"\."):
        check_coverage(result)  # does not raise: the check exits 0


@pytest.mark.parametrize("payload_path", [EMBED_INDEX, ATLAS_LAYOUT])
def test_a_stale_entry_still_blocks_even_when_coverage_only_warns(
    payload_path: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    payload: Any = (
        {"pages": [["pdf1", 1], ["gone", 7]]}
        if payload_path == EMBED_INDEX
        else {"points": [{"card_id": "pdf1", "page": 1}, {"card_id": "gone", "page": 7}]}
    )
    result = _result(payload_path, payload, monkeypatch, tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(AssertionError, match="gone:7"):
            check_coverage(result)


def test_a_complete_payload_neither_warns_nor_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    result = _result(THUMBS, {"thumbs": {"pdf1": "pdf1.webp"}}, monkeypatch, tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        check_coverage(result)


@pytest.mark.parametrize("payload_path", [CARD_PROVENANCE, QC_COVERAGE])
def test_payloads_held_at_blocking(payload_path: str) -> None:
    """A missing card-provenance entry fails the site build (provenanceEntry
    throws); a stale QC payload misstates the methodology page's figures. Both
    stay blocking until the operator rules otherwise."""
    assert spec_for(payload_path).missing_is_warning is False


@pytest.mark.parametrize("payload_path", list(_MISSING_ONE))
def test_flipped_payloads_are_declared_warning(payload_path: str) -> None:
    assert spec_for(payload_path).missing_is_warning is True
