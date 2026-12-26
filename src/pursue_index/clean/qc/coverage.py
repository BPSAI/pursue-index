"""QC coverage status for every distinct manifest card.

The clean-QC bundle lists the cards the page-level judge covered and says
nothing about the rest, so an unverified card was absent rather than marked.
This module gives every distinct card_id in the manifest exactly one status:

* ``judged``                — the card is in the clean-QC bundle and the
                              bundle's ``page_count`` equals the card's
                              current page count (see below).
* ``partially_judged``      — in the bundle, but its page count has changed
                              since the sweep (e.g. a re-OCR added pages);
                              ``judged_pages`` / ``current_pages`` recorded.
* ``stale``                 — page count matches, but the bundle's
                              ``judged_pages_digest`` no longer matches the
                              card's current ``source_page_sha256`` values
                              (a re-OCR or re-clean changed page CONTENTS
                              without changing the page COUNT). See
                              ``pursue_index.clean.qc.staleness`` (R7C.15).
                              Only assessed when both the bundle carries a
                              digest and ``page_shas`` is complete for the
                              card; otherwise it is unverifiable and the
                              legacy ``judged`` classification stands.
* ``unverified_transcript`` — an AUD card with transcript text in pages.json,
                              and no completed second-engine comparison yet.
* ``asr_verified``          — an AUD card whose second-engine comparison
                              (see ``pursue_index.transcribe.asr_diff``,
                              R7C.27) completed at/above the committed
                              agreement threshold, so no span was flagged.
                              Despite the name, this is not an accuracy
                              check: it records that two engines agreed,
                              which a shared mishearing would also produce.
                              A distinct status, NOT ``judged``: it never
                              enters the judged set the digest and
                              vision-text checks read.
* ``review``                — the same comparison completed below the
                              threshold: the disagreeing spans need a human
                              pass.
* ``operator_reviewed_vision`` — an IMG card, or a card that is only a video,
                              whose vision description is in the Operator's
                              review record
                              (``data/vision-review-record.json``). Described
                              means its image-observations sidecar renders
                              text through the loader the site uses
                              (``observation_text_for``); index membership
                              alone is not enough. The record covers images
                              only, so in practice this is an image.
* ``unverified_vision``     — the same, for a card not in that record: every
                              described video, and any described image the
                              record does not list. The status only says the
                              judge does not cover the card; ``asset_types``
                              tells an image from a video.
* ``no_text``               — no text of any kind in pages.json and no vision
                              description (a video not yet described).
* ``unverified_other``      — anything else, e.g. a document with OCR text the
                              judge has not covered, or a card listed in the
                              image-observations index whose sidecar is
                              missing or malformed. Listed by id, each with a
                              reason, so nothing hides.

Checked in that order, so a card with several asset rows (a PDF paired with
a video) takes the strongest status its sources support.

The bundle's ``page_count`` is the number of cleanup rows the judge graded
for the card (``pursue_index.clean.qc.runner.run_card`` grades every row of
the cleanup sidecar, one per OCR page, including pages the cleanup skipped as
empty input). The current count is therefore every distinct page row the
card has in pages.json, with or without text.

Judged cards can also hold image-only pages whose text is our own vision
description rather than OCR (see ``pursue_index.embed.image_observations``);
the cleanup pass skipped those pages as empty input, so the judge had no
cleaned text for them. They are named per card as ``vision_text_pages``.

A card that publishes a description with an exception in the review record
states it as ``review_exception``.

Pure: callers pass parsed JSON. Output is sorted and carries no wall-clock
time beyond what the inputs record.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from typing import Any

from pursue_index.clean.qc.staleness import is_stale
from pursue_index.embed.image_observations import OBSERVATIONS_HEADER, observed_card_ids
from pursue_index.vision_review import exceptions_by_card, reviewed_cards

# 2: ``operator_reviewed_vision`` split from ``unverified_vision``, which in
# version 1 covered every described card, reviewed or not.
SCHEMA_VERSION = 2

STATUSES: tuple[str, ...] = (
    "judged",
    "partially_judged",
    "stale",
    "unverified_transcript",
    "asr_verified",
    "review",
    "operator_reviewed_vision",
    "unverified_vision",
    "no_text",
    "unverified_other",
)


def _asset_types(manifest: Mapping[str, Any]) -> dict[str, set[str]]:
    types: dict[str, set[str]] = {}
    for row in manifest["cards"]:
        types.setdefault(row["card_id"], set()).add(row.get("asset_type") or "")
    return types


def _cards_with_text(pages: Iterable[Mapping[str, Any]]) -> set[str]:
    return {p["card_id"] for p in pages if (p.get("text") or "").strip()}


def _judged_ids(bundle: Mapping[str, Any]) -> set[str]:
    return {c["card_id"] for c in bundle["cards"]}


def _judged_page_counts(bundle: Mapping[str, Any]) -> dict[str, int]:
    return {c["card_id"]: int(c["page_count"]) for c in bundle["cards"]}


def _judged_digests(bundle: Mapping[str, Any]) -> dict[str, str]:
    """``{card_id: judged_pages_digest}`` for bundle cards that carry one.

    A card absent here (older bundle, published before R7C.15) is
    unverifiable, not stale -- see ``staleness.is_stale``.
    """
    return {
        c["card_id"]: c["judged_pages_digest"]
        for c in bundle["cards"]
        if "judged_pages_digest" in c
    }


def bundle_missing_digests(bundle: Mapping[str, Any]) -> bool:
    """True when any bundle card predates the ``judged_pages_digest`` field.

    Drives the one-line backward-compatibility notice
    ``scripts/build_qc_coverage.py`` prints -- a legacy bundle still
    classifies its cards ``judged`` by page_count alone.
    """
    return any("judged_pages_digest" not in c for c in bundle["cards"])


def _current_page_counts(pages: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Distinct page rows per card, text or not (the judge's eligibility)."""
    seen: dict[str, set[int]] = {}
    for p in pages:
        seen.setdefault(p["card_id"], set()).add(int(p["page"]))
    return {cid: len(pgs) for cid, pgs in seen.items()}


def _described_cards(observation_text: Mapping[tuple[str, int], str]) -> set[str]:
    """Cards with at least one rendered page carrying more than the header."""
    out: set[str] = set()
    for (card_id, _page), text in observation_text.items():
        body = text.split("]]", 1)[1] if text.startswith(OBSERVATIONS_HEADER) else text
        if body.strip():
            out.add(card_id)
    return out


_REASON_NO_SIDECAR_TEXT = (
    "listed in the image-observations index, but its sidecar is missing, "
    "malformed or renders no description"
)
_REASON_UNCATEGORISED_TEXT = "carries text that no QC status covers"


def _other_reasons(
    statuses: Mapping[str, str],
    observations: Mapping[str, Any],
    observation_text: Mapping[tuple[str, int], str],
) -> dict[str, str]:
    listed = set(observed_card_ids(observations))
    described = _described_cards(observation_text)
    return {
        cid: _REASON_NO_SIDECAR_TEXT if cid in listed - described else _REASON_UNCATEGORISED_TEXT
        for cid in sorted(statuses)
        if statuses[cid] == "unverified_other"
    }


def classify_cards(
    manifest: Mapping[str, Any],
    bundle: Mapping[str, Any],
    pages: Iterable[Mapping[str, Any]],
    observations: Mapping[str, Any],
    observation_text: Mapping[tuple[str, int], str],
    page_shas: Mapping[str, Mapping[int, str]] | None = None,
    asr_diff_status: Mapping[str, str] | None = None,
    reviewed: Collection[str] = (),
) -> dict[str, str]:
    """``{card_id: status}`` for every distinct card_id in the manifest.

    ``observations`` is the parsed image-observations index;
    ``observation_text`` is what ``observation_text_for`` rendered from its
    sidecars. ``page_shas`` (R7C.15) is ``{card_id: {page: source_page_sha256}}``
    from ``pages-cleaned.json`` (see ``staleness.card_page_shas``); omitted
    or incomplete for a card, that card's digest is unverifiable and the
    legacy page-count-only classification stands. ``asr_diff_status``
    (R7C.27) is ``{card_id: "judged" | "review"}`` from a completed
    second-engine comparison (``pursue_index.transcribe.asr_diff``); the
    caller (``build_asr_diff_bundle.as_status_map``) has already re-derived it
    from the agreement evidence, so a tampered bundle cannot mint ``judged``.
    It only ever overrides an AUD card's classification. ``reviewed`` is the
    cards in the Operator's review record.
    """
    pages = list(pages)
    types = _asset_types(manifest)
    judged_pages = _judged_page_counts(bundle)
    judged_digests = _judged_digests(bundle)
    page_shas = page_shas or {}
    asr_diff_status = asr_diff_status or {}
    current_pages = _current_page_counts(pages)
    with_text = _cards_with_text(pages)
    listed = set(observed_card_ids(observations))
    described = _described_cards(observation_text)
    statuses: dict[str, str] = {}
    for card_id, kinds in types.items():
        if card_id in judged_pages:
            page_count = current_pages.get(card_id, 0)
            if judged_pages[card_id] != page_count:
                status = "partially_judged"
            elif is_stale(
                judged_digests.get(card_id), page_count, page_shas.get(card_id, {})
            ):
                status = "stale"
            else:
                status = "judged"
        elif "AUD" in kinds and card_id in asr_diff_status and card_id in with_text:
            status = "asr_verified" if asr_diff_status[card_id] == "judged" else "review"
        elif "AUD" in kinds and card_id in with_text:
            status = "unverified_transcript"
        elif card_id in described and ("IMG" in kinds or kinds == {"VID"}):
            status = "operator_reviewed_vision" if card_id in reviewed else "unverified_vision"
        elif card_id not in with_text and card_id not in listed:
            status = "no_text"
        else:
            status = "unverified_other"
        statuses[card_id] = status
    return statuses


def _vision_text_pages(pages: Iterable[Mapping[str, Any]], card_ids: set[str]) -> dict[str, list[int]]:
    found: dict[str, list[int]] = {}
    for p in pages:
        if p["card_id"] in card_ids and (p.get("text") or "").startswith(OBSERVATIONS_HEADER):
            found.setdefault(p["card_id"], []).append(int(p["page"]))
    return {cid: sorted(set(pgs)) for cid, pgs in found.items()}


def _card_entries(
    statuses: Mapping[str, str],
    types: Mapping[str, set[str]],
    bundle: Mapping[str, Any],
    pages: list[Mapping[str, Any]],
    vision_pages: Mapping[str, list[int]],
    exceptions: Mapping[str, str],
) -> list[dict[str, Any]]:
    judged_pages = _judged_page_counts(bundle)
    current_pages = _current_page_counts(pages)
    cards: list[dict[str, Any]] = []
    for card_id in sorted(statuses):
        entry: dict[str, Any] = {
            "card_id": card_id,
            "asset_types": sorted(types[card_id]),
            "status": statuses[card_id],
        }
        if statuses[card_id] == "partially_judged":
            entry["judged_pages"] = judged_pages[card_id]
            entry["current_pages"] = current_pages.get(card_id, 0)
        if card_id in vision_pages:
            entry["vision_text_pages"] = vision_pages[card_id]
        publishes_description = (
            statuses[card_id] == "operator_reviewed_vision" or card_id in vision_pages
        )
        if card_id in exceptions and publishes_description:
            entry["review_exception"] = exceptions[card_id]
        cards.append(entry)
    return cards


def _provenance(manifest: Mapping[str, Any], bundle: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "manifest_csv_sha256": manifest["csv_sha256"],
        "manifest_fetched_at": manifest["fetched_at"],
        "clean_qc_bundle": {
            "bundle_schema_version": bundle["bundle_schema_version"],
            "generated_at": bundle["generated_at"],
            "runner_version": bundle["runner_version"],
            "judge_model": bundle["judge_model"],
        },
    }


def build_coverage(
    manifest: Mapping[str, Any],
    bundle: Mapping[str, Any],
    pages: Iterable[Mapping[str, Any]],
    observations: Mapping[str, Any],
    observation_text: Mapping[tuple[str, int], str],
    page_shas: Mapping[str, Mapping[int, str]] | None = None,
    asr_diff_status: Mapping[str, str] | None = None,
    review_record: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The ``qc-coverage.json`` document.

    ``page_shas`` (R7C.15) is ``{card_id: {page: source_page_sha256}}`` from
    ``pages-cleaned.json``; ``asr_diff_status`` (R7C.27) is
    ``{card_id: "judged" | "review"}`` from a completed second-engine
    comparison -- see ``classify_cards``. ``review_record`` is the parsed
    ``data/vision-review-record.json``; without it no description counts as
    reviewed.
    """
    review_record = review_record or {"reviews": []}
    pages = list(pages)
    types = _asset_types(manifest)
    # A card that left the corpus after the sweep: listed, never counted.
    stray = sorted(_judged_ids(bundle) - types.keys())
    statuses = classify_cards(
        manifest, bundle, pages, observations, observation_text, page_shas,
        asr_diff_status, reviewed_cards(review_record),
    )
    reasons = _other_reasons(statuses, observations, observation_text)
    judged = {cid for cid, s in statuses.items() if s in ("judged", "partially_judged")}
    vision_pages = _vision_text_pages(pages, judged)
    cards = _card_entries(
        statuses, types, bundle, pages, vision_pages, exceptions_by_card(review_record)
    )

    counts = {s: 0 for s in STATUSES}
    for status in statuses.values():
        counts[status] += 1

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_from": _provenance(manifest, bundle),
        "total_cards": len(cards),
        "status_counts": counts,
        "unverified_other": sorted(reasons),
        "unverified_other_reasons": reasons,
        "bundle_cards_not_in_manifest": stray,
        "bundle_missing_digests": bundle_missing_digests(bundle),
        "vision_text_pages_in_judged_cards": {
            "cards": len(vision_pages),
            "pages": sum(len(p) for p in vision_pages.values()),
        },
        "cards": cards,
    }
