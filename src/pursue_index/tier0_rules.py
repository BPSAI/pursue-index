"""The prior-release phrasings the Tier-0 sweep recognises, and their order.

Each rule targets a concrete assertion in a card's description and fixes the
tier and prior source it establishes. :mod:`pursue_index.tier0_sweep` turns the
reading chosen here into a claim.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from pursue_index.provenance import ProvenanceTier
from pursue_index.tier0_subject import is_about_other_material

__all__ = ["Rule", "first_match"]


class Rule(NamedTuple):
    """One prior-release phrasing and the claim it produces when matched."""

    name: str
    pattern: re.Pattern[str]
    tier: ProvenanceTier
    prior_source: str | None  # static label, or None to read a capture group
    prior_source_group: int | None
    date_group: int | None
    own_subject_only: bool = False  # ignore a release of accompanying material


def _c(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# Ordered most-specific first; the first matching rule wins for a card. Each
# regex targets a concrete prior-release assertion, never a lone keyword.
_RULES: tuple[Rule, ...] = (
    # FBI 62-HQ-83894: "partially posted on FBI vault ... some pages missing".
    Rule("fbi_vault_partial",
         _c(r"partially\s+posted\s+on[^.]*?\bvault\b"),
         ProvenanceTier.PREVIOUSLY_RELEASED_IN_PART, "FBI Vault", None, None),
    # Pantex: pages "originally released ... in a more redacted form on <date>".
    Rule("originally_released_redacted",
         _c(r"originally\s+released\b[^.]*?more\s+redacted\s+form\s+on\s+"
            r"([A-Z][a-z]+\s+\d{1,2},\s+\d{4})"),
         ProvenanceTier.PREVIOUSLY_RELEASED_IN_PART, "prior PURSUE release", None, 1),
    # "This document was originally released on <domain> on <date>". The ODNI
    # narrative says this of its accompanying imagery, which is not a claim.
    Rule("originally_released_dated",
         _c(r"originally\s+released\s+on\s+(\S+)\s+on\s+"
            r"([A-Z][a-z]+\s+\d{1,2},\s+\d{4})"),
         ProvenanceTier.PREVIOUSLY_RELEASED, None, 1, 2, own_subject_only=True),
    # COMETA: "previously published in <outlet> in <year>" (year only, no date).
    Rule("previously_published",
         _c(r"previously\s+published\s+in\s+([^.)]+?)\s+in\s+\d{4}"),
         ProvenanceTier.CONTENT_PREVIOUSLY_PUBLISHED, None, 1, None),
    # Apollo photo: "previously released" (distinct from "never before released").
    Rule("previously_released",
         _c(r"previously\s+released"),
         ProvenanceTier.PREVIOUSLY_RELEASED, "prior public release", None, None),
    # CIA-019: "released by the National Archives ...".
    Rule("released_by_archive",
         _c(r"released\s+by\s+(the\s+National\s+Archives[^.]*)"),
         ProvenanceTier.PREVIOUSLY_RELEASED, None, 1, None),
)


def first_match(description: str) -> tuple[Rule, re.Match[str]] | None:
    """The most specific prior-release phrasing this description asserts.

    ``_RULES`` runs most-specific first, so the first hit is the card's reading:
    it fixes both the tier and the source the government pointed at. That makes
    it the *only* reading — a later rule describes a different assertion, and
    pairing its tier with this card would state something the description does
    not.

    An ``own_subject_only`` rule reads the first match that is about the card
    itself. If it matches only accompanying material the card has no reading: a
    weaker rule below could be describing that same material.
    """
    for rule in _RULES:
        matches = list(rule.pattern.finditer(description))
        if not matches:
            continue
        for match in matches:
            if not (rule.own_subject_only and is_about_other_material(description, match.start())):
                return rule, match
        return None
    return None
