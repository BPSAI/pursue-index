"""Key functions for the ``card-provenance.json`` coverage spec.

The payload is written by ``web/scripts/build_card_provenance.mjs``. These keys
re-derive each card's claim state from the claim artifacts with the pipeline's
own tier precedence, so the gate does not trust the builder's join.

Byte and fetch facts are left out on purpose: the site build rewrites the payload
from the registry every time (npm ``prebuild``), so registry rows that land
between releases reach the pages without a release rebuild.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pursue_index.claim_precedence import primary_tier
from pursue_index.provenance import ProvenanceTier
from pursue_index.row_key import row_keys
from tests.support.payload_coverage import Key
from tests.support.payload_specs_qc import MANIFEST

CARD_PROVENANCE = "web/public/data/card-provenance.json"
TIER0_CLAIMS = "data/provenance/tier0-manifest-claims.json"
IDENTIFIER_CLAIMS = "data/provenance/identifier-claims.json"
NTRS_CLAIMS = "data/provenance/ntrs-claims.json"
ERA_BUCKETS = "data/provenance/era-buckets.json"
CLAIM_ARTIFACTS = (TIER0_CLAIMS, IDENTIFIER_CLAIMS, NTRS_CLAIMS)


def eligible_card_claims(sources: Mapping[str, Any]) -> set[Key]:
    """``(card_id, claim tier or claim state)`` for every distinct manifest card."""
    manifest = sources[MANIFEST]
    csv_sha = manifest["csv_sha256"]

    def current(rel: str, field: str) -> list[dict[str, Any]]:
        doc = sources[rel]
        return doc[field] if doc["csv_sha256"] == csv_sha else []

    tiers: dict[str, set[ProvenanceTier]] = {}
    for rel in CLAIM_ARTIFACTS:
        for claim in current(rel, "claims"):
            tiers.setdefault(claim["row_key"], set()).add(ProvenanceTier(claim["tier"]))
    checked = {row["row_key"] for row in current(ERA_BUCKETS, "cards")}

    rows: dict[str, list[str]] = {}
    for card, key in zip(manifest["cards"], row_keys(manifest["cards"]), strict=True):
        rows.setdefault(card["card_id"], []).append(key)
    keys: set[Key] = set()
    for card_id, card_rows in rows.items():
        tier = primary_tier({t for key in card_rows for t in tiers.get(key, ())})
        state = "no_claim" if checked.issuperset(card_rows) else "not_processed"
        keys.add((card_id, tier.value if tier else state))
    return keys


def shipped_card_claims(doc: Any) -> set[Key]:
    return {
        (card_id, entry["claim"]["tier"] if entry["claim"] else entry["claim_status"])
        for card_id, entry in doc["cards"].items()
    }
