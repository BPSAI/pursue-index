"""Tests for *what* an "originally released on <source> on <date>" sentence is about.

A description often mentions material that travels with the card's document:
accompanying imagery, a video, an enclosure. A prior release of that material
says nothing about the document, so it yields no claim. A sentence about the
document itself still does.
"""

from __future__ import annotations

from datetime import date

import pytest

from pursue_index.provenance import ProvenanceTier
from pursue_index.tier0_sweep import detect_claim, sweep

_RELEASED = "originally released on war.gov/UFO on May 8, 2026"


def _card(description: str) -> dict:
    return {
        "card_id": "t0-subject",
        "title": "Synthetic narrative",
        "asset_filename": "t0-subject.pdf",
        "description": description,
    }


def test_the_odni_accompanying_imagery_sentence_yields_no_claim() -> None:
    card = _card(
        "This account is accompanied by infrared imagery taken during the same "
        "exercise by other federal officials from the ground, originally released "
        "on war.gov/UFO on May 8, 2026."
    )
    result = sweep({"cards": [card]})
    assert result.claims == []
    # The source it names is an address; the sentence is about something else.
    assert result.uncitable_prior_source == 0


@pytest.mark.parametrize(
    "subject",
    [
        "The accompanying report was",
        "The infrared imagery was",
        "The video referenced in this document was",
        "The attachments to this memo were",
        "Enclosure 2 was",
        "This accompanying video was",
        "The accompanying report from the U.S. Navy was",
    ],
)
def test_a_release_of_other_material_yields_no_claim(subject: str) -> None:
    assert detect_claim(_card(f"This is a written account. {subject} {_RELEASED}.")) is None


@pytest.mark.parametrize(
    "subject",
    [
        "This document was",
        "This document, accompanied by infrared imagery, was",
        "It is accompanied by infrared imagery. This document was",
        "This video was",
        "These infrared images were",
    ],
)
def test_a_release_of_the_card_itself_is_still_claimed(subject: str) -> None:
    claim = detect_claim(_card(f"{subject} {_RELEASED}."))
    assert claim is not None
    assert claim.tier is ProvenanceTier.PREVIOUSLY_RELEASED
    assert claim.prior_source == "war.gov/UFO"
    assert claim.stated_date == date(2026, 5, 8)


def test_a_later_sentence_about_the_document_is_the_one_claimed() -> None:
    own = "This document was originally released on example.gov on May 22, 2026."
    claim = detect_claim(_card(f"The accompanying imagery was {_RELEASED}. {own}"))
    assert claim is not None
    assert claim.evidence.startswith("This document was")
    assert claim.stated_date == date(2026, 5, 22)


def test_a_weaker_rule_does_not_claim_the_other_material_instead() -> None:
    description = f"The accompanying imagery was {_RELEASED}. The imagery was previously released in a lower resolution."
    assert detect_claim(_card(description)) is None
