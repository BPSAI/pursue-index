"""One card's NTRS search result, and carrying it to a later manifest.

A result depends only on the card it was made for: which file, its title (the
query and the match), its asset and its release date (the comparison). Those
facts are stored with the result as ``card_identity``, so when the manifest
changes, the result of a card whose identity did not change is kept and only new
or changed cards are searched again. Row numbers are not part of the identity: a
kept result takes the ``row_key`` its card has in the new manifest.

Pure functions over parsed JSON; no I/O.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from pursue_index.catalogue_dates import card_release_date
from pursue_index.file_counts import file_key_of
from pursue_index.provenance import NO_PRIOR_RELEASE_DISCLAIMER
from pursue_index.resolved_claim import ResolvedClaim
from pursue_index.row_key import NO_CARD_ID_PREFIX, row_keys

__all__ = [
    "RESULT_CLAIM",
    "RESULT_NOT_SEARCHED",
    "RESULT_NO_COPY",
    "RESULT_NO_RELEASE_DATE",
    "RESULT_POST_DATING",
    "RESULT_UNDATED",
    "SOURCE_LABEL",
    "CardSearch",
    "card_identity",
    "carry_forward",
    "is_comparable",
]

SOURCE_LABEL = "NASA NTRS"

RESULT_CLAIM = "claim"
RESULT_POST_DATING = "post_dating_copy_found"
RESULT_NO_COPY = "no_copy_found"
RESULT_UNDATED = "match_undated"
RESULT_NO_RELEASE_DATE = "release_date_unreadable"
RESULT_NOT_SEARCHED = "not_searched_empty_title"

_NOTES = {
    RESULT_CLAIM: "a record with this title was distributed before the card's release date",
    RESULT_POST_DATING: "every located copy is dated on or after the card's release date",
    RESULT_NO_COPY: f"this search found no copy; {NO_PRIOR_RELEASE_DISCLAIMER}",
    RESULT_UNDATED: "a record matched by title but carries no usable date; no claim made",
    RESULT_NO_RELEASE_DATE: "the card's release date is unreadable, so no comparison was made",
    RESULT_NOT_SEARCHED: "the title is empty after normalisation, so nothing was searched",
}

#: ``card_id`` and the identity fields, as one comparable value.
_Identity = tuple[str, ...]


def card_identity(card: dict[str, Any]) -> dict[str, str]:
    """What a result depends on besides the ``card_id`` stored beside it."""
    released = card_release_date(card)
    return {
        "title": str(card.get("title") or ""),
        "asset": str(card.get("asset_url") or card.get("asset_filename") or card.get("dvids_video_id") or ""),
        "release_date": released.isoformat() if released else "",
    }


@dataclass(frozen=True)
class CardSearch:
    """One card's search: what was asked, when, and what it came to."""

    card_id: str
    query: str
    searched_date: date
    result: str
    claim: ResolvedClaim | None = None
    copies: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    row_key: str = ""
    search_shared_from: str = ""
    identity: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        shared = {"search_shared_from": self.search_shared_from} if self.search_shared_from else {}
        return {
            "card_id": self.card_id,
            "row_key": self.row_key,
            "card_identity": self.identity,
            "source": SOURCE_LABEL,
            "query": self.query,
            "searched_date": self.searched_date.isoformat(),
            "result": self.result,
            "note": _NOTES[self.result],
            "copies": list(self.copies),
            **shared,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], claim: ResolvedClaim | None) -> CardSearch:
        return cls(
            card_id=data["card_id"],
            query=data["query"],
            searched_date=date.fromisoformat(data["searched_date"]),
            result=data["result"],
            claim=claim,
            copies=tuple(data.get("copies", ())),
            row_key=data["row_key"],
            search_shared_from=data.get("search_shared_from", ""),
            identity=data.get("card_identity", {}),
        )


def _key(card_id: str, identity: dict[str, str]) -> _Identity:
    """A ``no-card-id-<i>`` key is a position, not an identity, so it compares as no id."""
    own = "" if card_id.startswith(NO_CARD_ID_PREFIX) else card_id
    return (own, identity["title"], identity["asset"], identity["release_date"])


def _same_manifest(stored: dict[str, Any], manifest: dict[str, Any]) -> bool:
    return bool(stored.get("csv_sha256")) and stored["csv_sha256"] == manifest.get("csv_sha256")


def is_comparable(stored: dict[str, Any], manifest: dict[str, Any]) -> bool:
    """Whether every stored result can be compared with the cards of ``manifest``.

    False for results written before ``card_identity`` was recorded, unless they
    were made for this manifest: then the row each one names supplies it.
    """
    searches = stored.get("searches")
    if not isinstance(searches, list):
        return False
    return _same_manifest(stored, manifest) or all(s.get("card_identity") for s in searches)


def _stored_searches(stored: dict[str, Any], manifest: dict[str, Any]) -> Iterator[CardSearch]:
    """The stored results that name their card. A claim result without its claim is left out."""
    claims = {c.get("row_key"): c for c in stored.get("claims", [])}
    cards = manifest.get("cards", [])
    rows = dict(zip(row_keys(cards), cards, strict=True)) if _same_manifest(stored, manifest) else {}
    for raw in stored.get("searches", []):
        key = raw.get("row_key")
        identity = raw.get("card_identity") or (card_identity(rows[key]) if key in rows else None)
        claimed = raw["result"] == RESULT_CLAIM
        if not key or not identity or (claimed and key not in claims):
            continue
        claim = ResolvedClaim.from_dict(claims[key]) if claimed else None
        yield replace(CardSearch.from_dict(raw, claim), identity=identity)


def carry_forward(stored: dict[str, Any], manifest: dict[str, Any]) -> dict[str, CardSearch]:
    """The stored results that still hold for ``manifest``, by the row's key there.

    ``search_shared_from`` is re-pointed at the first kept row of the same request.
    """
    known: dict[_Identity, CardSearch] = {}
    for search in _stored_searches(stored, manifest):
        known.setdefault(_key(search.card_id, search.identity), search)
    kept: dict[str, CardSearch] = {}
    first_of: dict[str, str] = {}
    cards = manifest.get("cards", [])
    for key, card in zip(row_keys(cards), cards, strict=True):
        own_id = str(card.get("card_id") or "")
        found = known.get(_key(own_id, card_identity(card)))
        if found is None:
            continue
        first = first_of.setdefault(found.search_shared_from or found.row_key, key)
        card_id = file_key_of(own_id, key)
        kept[key] = replace(
            found,
            card_id=card_id,
            row_key=key,
            claim=replace(found.claim, card_id=card_id, row_key=key) if found.claim else None,
            search_shared_from="" if first == key else first,
        )
    return kept
