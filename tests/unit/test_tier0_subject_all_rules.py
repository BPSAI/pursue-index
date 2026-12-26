"""Every prior-release rule reads only sentences about the card itself.

A release of accompanying imagery, an appendix or an enclosure says nothing about
the card's document, whichever phrasing states it. The same phrasing about the
document is still a claim.
"""

from __future__ import annotations

import pytest

from pursue_index.provenance import ProvenanceTier
from pursue_index.tier0_rules import _RULES, first_match
from pursue_index.tier0_sweep import detect_claim

_IN_PART = ProvenanceTier.PREVIOUSLY_RELEASED_IN_PART
_RELEASED = ProvenanceTier.PREVIOUSLY_RELEASED
_PUBLISHED = ProvenanceTier.CONTENT_PREVIOUSLY_PUBLISHED

#: Rule name -> (the predicate that rule recognises, the tier it claims).
_PREDICATES = {
    "fbi_vault_partial": ("partially posted on FBI vault with some pages missing", _IN_PART),
    "originally_released_redacted": ("originally released in a more redacted form on May 22, 2026", _IN_PART),
    "originally_released_dated": ("originally released on example.gov on May 8, 2026", _RELEASED),
    "previously_published": ("previously published in the magazine VDS in 1999", _PUBLISHED),
    "previously_released": ("previously released in a lower resolution", _RELEASED),
    "released_by_archive": ("released by the National Archives of Australia", _RELEASED),
}
_EACH_RULE = pytest.mark.parametrize("rule", list(_PREDICATES))


def _card(description: str) -> dict:
    return {"card_id": "t0-rules", "title": "Synthetic", "asset_filename": "t0.pdf", "description": description}


def test_every_rule_is_covered_here() -> None:
    assert [r.name for r in _RULES] == list(_PREDICATES)


@_EACH_RULE
@pytest.mark.parametrize("subject", ["The accompanying imagery", "Appendix B", "Enclosure 2"])
def test_a_release_of_other_material_is_no_claim(rule: str, subject: str) -> None:
    assert detect_claim(_card(f"This is a written account. {subject} was {_PREDICATES[rule][0]}.")) is None


@_EACH_RULE
def test_a_release_of_the_document_is_still_claimed(rule: str) -> None:
    predicate, tier = _PREDICATES[rule]
    description = f"This document was {predicate}."
    found = first_match(description)
    assert found is not None and found[0].name == rule
    claim = detect_claim(_card(description))
    assert claim is not None and claim.tier is tier


@_EACH_RULE
def test_other_material_does_not_hide_a_sentence_about_the_document(rule: str) -> None:
    """Under any rule, including one ranked above the document's own phrasing."""
    predicate, tier = _PREDICATES[rule]
    for other, _ in _PREDICATES.values():
        claim = detect_claim(_card(f"The accompanying imagery was {other}. This document was {predicate}."))
        assert claim is not None, other
        assert claim.tier is tier
        assert claim.evidence.startswith("This document was")


@pytest.mark.parametrize(
    "description",
    [
        "The accompanying imagery was originally released on example.gov on May 8, 2026. It was previously released in part.",
        "The report includes previously released infrared imagery.",
        "This document discusses a previously released video.",
        "Annex C was previously released.",
        "The appendices were previously released.",
    ],
)
def test_wording_that_points_at_other_material_is_no_claim(description: str) -> None:
    assert detect_claim(_card(description)) is None


@pytest.mark.parametrize(
    "description",
    [
        "While this photo has been previously released and discussed, there is no consensus.",
        "This is a previously released video.",
        "This document was previously released in video form.",
        "This file has an Appendix B. This document was previously released.",
        "This document was declassified. It was previously released.",
    ],
)
def test_wording_about_the_card_is_claimed(description: str) -> None:
    assert detect_claim(_card(description)) is not None
