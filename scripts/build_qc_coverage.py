#!/usr/bin/env python3
"""Build ``web/public/data/qc-coverage.json``: a QC status for every card.

Reads the promoted manifest, the clean-QC bundle, pages.json (chunk-aware),
the image-observations index and the Operator's review record
(``data/vision-review-record.json``), and writes one entry per distinct
card_id with its status (see ``pursue_index.clean.qc.coverage``). Committed
inputs only, so it runs anywhere the repo is checked out. Deterministic: a
rebuild over unchanged inputs is byte-identical.

Also reads ``pages-cleaned.json`` (chunk-aware) for each page's committed
``source_page_sha256`` and recomputes each judged card's digest against
the bundle's ``judged_pages_digest`` (R7C.15). A mismatch is a ``stale``
card -- a re-OCR or re-clean that changed page CONTENTS without changing
the page COUNT. Its verdict is dropped from the payload (the card shows
as unjudged), a WARN line names it, and the exit code stays 0. Each judged page must also be tied, per page, to the OCR
text published now (``pursue_index.clean.qc.page_provenance``): cleaned from
the OCR row the corpus selects, and that OCR text is what pages.json
publishes (or, for an image-only page, pages.json publishes a vision
description or nothing); any page that cannot be tied fails the gate. A bundle published before R7C.15 (no digest field) prints
a one-line backward-compatibility notice instead and classifies as
before.

Usage::

    python scripts/build_qc_coverage.py
"""

from __future__ import annotations

import sys
from pathlib import Path

# Code is loaded from where this script lives, never from the data root
# (cwd / PURSUE_REPO_ROOT), so this runs before any pursue_index import.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import argparse
import json

import build_asr_diff_bundle

from pursue_index import get_logger
from pursue_index.paths import repo_root

REPO_ROOT = repo_root()

from pursue_index.clean.qc.coverage import build_coverage
from pursue_index.clean.qc.page_provenance import provenance_gaps, published_pages
from pursue_index.clean.qc.staleness import card_page_shas
from pursue_index.embed.image_observations import observation_text_for, observed_card_ids
from pursue_index.release.chunked_asset import asset_exists, read_asset_json
from pursue_index.transcribe import asr_diff_sidecar as sidecar
from pursue_index.vision_review import load_review_record

log = get_logger(__name__)

DEFAULT_MANIFEST = REPO_ROOT / "data" / "manifests" / "latest.json"
DEFAULT_BUNDLE = REPO_ROOT / "web" / "public" / "data" / "clean-qc-bundle.json"
DEFAULT_PAGES = REPO_ROOT / "web" / "public" / "data" / "pages.json"
DEFAULT_PAGES_CLEANED = REPO_ROOT / "web" / "public" / "data" / "pages-cleaned.json"
DEFAULT_OBSERVATIONS = REPO_ROOT / "web" / "src" / "data" / "image-observations" / "index.json"
DEFAULT_ASR_DIFF_BUNDLE = REPO_ROOT / "web" / "public" / "data" / "asr-diff-bundle.json"
DEFAULT_OUT = REPO_ROOT / "web" / "public" / "data" / "qc-coverage.json"


class _AssetReader:
    """Reads each chunked asset once per run and replays the outcome.

    ``read_asset_json`` reassembles a chunked asset on every call; ``build`` and
    the digest-verification pass need the same assets, so the first read of a
    path is kept -- the parsed data, or the exception it raised, which is
    re-raised on each later request so error handling is unchanged.
    """

    def __init__(self) -> None:
        self._seen: dict[Path, tuple[object, BaseException | None]] = {}

    def read(self, path: Path):
        if path not in self._seen:
            try:
                self._seen[path] = (read_asset_json(path), None)
            except (OSError, ValueError) as exc:
                self._seen[path] = (None, exc)
        data, exc = self._seen[path]
        if exc is not None:
            raise exc
        return data


def _published_digests(pages: list[dict]) -> dict[str, str]:
    """``{card_id: digest}`` of the text pages.json publishes for each card."""
    by_card: dict[str, list[tuple[int, str]]] = {}
    for p in pages:
        by_card.setdefault(p["card_id"], []).append((p["page"], p.get("text") or ""))
    return {cid: sidecar.pages_digest(rows) for cid, rows in by_card.items()}


def _asr_diff_status(asr_diff_bundle_path: Path, pages: list[dict]) -> dict[str, str]:
    """``{card_id: status}`` from the published asr-diff bundle, or ``{}``
    when absent -- no second-engine comparison has been published yet,
    which is the state of the repo until an operator runs one (R7C.27).

    A ``judged`` verdict is honored only when the bundle's ``pages_digest``
    matches the text ``pages`` publishes for that card now; otherwise the
    comparison saw different text and the card stays unverified. ``review``
    needs no such binding: it only asks for a human look.
    """
    if not asset_exists(asr_diff_bundle_path):
        return {}
    try:
        return asr_diff_status_from(read_asset_json(asr_diff_bundle_path), pages)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        # Fails safe (cards revert to unverified_transcript) but never silently.
        log.warning("asr_diff.bundle.unreadable", path=str(asr_diff_bundle_path.name),
                    error=type(exc).__name__)
        return {}


def asr_diff_status_from(bundle: dict, pages: list[dict]) -> dict[str, str]:
    """``{card_id: status}`` for an already-loaded asr-diff ``bundle``: the
    rule ``_asr_diff_status`` applies, shared with the release gate's
    qc-coverage predicate so the two cannot drift. Raises on a malformed
    bundle; ``_asr_diff_status`` turns that into ``{}``."""
    statuses = build_asr_diff_bundle.as_status_map(bundle)
    digests = {c["card_id"]: c.get("pages_digest") for c in bundle["cards"]
               if isinstance(c, dict) and "card_id" in c}
    published = _published_digests(pages)
    out = {}
    for card_id, status in statuses.items():
        if status == "judged" and digests.get(card_id) != published.get(card_id):
            log.warning("asr_diff.bundle.text_mismatch", card_id=card_id)
            continue
        out[card_id] = status
    return out


def _page_shas(
    pages_cleaned_path: Path, reader: _AssetReader | None = None,
) -> tuple[dict[str, dict[int, str]], list[str]]:
    """``({card_id: {page: source_page_sha256}}, problems)``.

    ``pages-cleaned.json`` is itself optional (an OCR-pipeline output, not
    every checkout rebuilds it). Its absence alone verifies nothing, which is
    fine for a legacy bundle with no digest field; ``_verification_gaps``
    fails the gate closed when the bundle DOES carry digests. A malformed row
    is skipped on its own and named in ``problems`` -- one bad row never
    hides every card's shas or the row itself.
    """
    problems: list[str] = []
    try:
        if not asset_exists(pages_cleaned_path):
            return {}, problems
        doc = (reader or _AssetReader()).read(pages_cleaned_path)
    except (OSError, ValueError) as exc:
        return {}, [f"{pages_cleaned_path.name} unreadable: {type(exc).__name__}: {exc}"]
    if not isinstance(doc, dict):
        return {}, [f"{pages_cleaned_path.name} is {type(doc).__name__}, not an object"]
    shas = card_page_shas(doc, problems)
    return shas, [f"{pages_cleaned_path.name} {p}" for p in problems]


def _page_provenance_gaps(
    pages_cleaned_path: Path, pages_path: Path, card_ids: set[str],
    observations: dict[tuple[str, int], str], reader: _AssetReader | None = None,
) -> list[str]:
    """Per judged page: tied to its current OCR row and pages.json text?
    (``pursue_index.clean.qc.page_provenance``)."""
    reader = reader or _AssetReader()
    try:
        pages = reader.read(pages_path)
    except (OSError, ValueError):
        return [f"{pages_path.name} unreadable: cannot tie cleaned pages to it"]
    if not isinstance(pages, list):
        # Name the shape, not every judged page as "not in pages.json".
        return [f"{pages_path.name} is {type(pages).__name__}, not a list of page rows"]
    current = published_pages(pages, observations)
    try:
        doc = reader.read(pages_cleaned_path)
    except (OSError, ValueError) as exc:
        return [f"{pages_cleaned_path.name} unreadable: {type(exc).__name__}: {exc}"]
    rows = doc.get("pages", []) if isinstance(doc, dict) else []
    return provenance_gaps(rows, current, card_ids, pages_cleaned_path.name)


def _observation_lookup(index_path: Path) -> dict[tuple[str, int], str]:
    """Each image-only page's vision text, rendered from the committed sidecars
    as the search payload renders it: an image-only page must publish exactly
    this. ``build`` has already read the index, so an unreadable one never
    reaches here; if it did, the empty lookup fails every vision page closed."""
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return observation_text_for(observed_card_ids(index), index_path.parent)


def _verification_gaps(
    bundle_path: Path, pages_cleaned_path: Path, statuses: dict[str, str],
    pages_path: Path, observations: dict[tuple[str, int], str],
    reader: _AssetReader | None = None,
) -> list[str]:
    """Why digests cannot be checked: one entry per problem, ``[]`` when fine.

    Fails closed per card as well as globally: a digest-bearing card whose
    committed shas are not one-per-judged-page, or any of whose pages cannot
    be tied to its current OCR row and pages.json text, reads as
    unverifiable here rather than silently classifying ``judged``. A legacy
    bundle (no digest on any card) has nothing to verify and yields ``[]``.
    """
    reader = reader or _AssetReader()
    bundle = reader.read(bundle_path)
    cards = [c for c in bundle.get("cards", []) if c.get("judged_pages_digest")]
    if not cards:
        return []
    if not asset_exists(pages_cleaned_path):
        return [f"{pages_cleaned_path.name} is missing"]
    shas, problems = _page_shas(pages_cleaned_path, reader)
    if not shas:
        return problems or [f"{pages_cleaned_path.name} carries no page shas"]
    # Only a card the classifier called judged was meant to be verified;
    # a partially judged one (page count changed) is legitimately skipped.
    judged = [c for c in cards if statuses.get(c["card_id"]) == "judged"]
    return problems + [
        f"{c['card_id']}: {len(shas.get(c['card_id'], {}))} page sha(s) for "
        f"{c.get('page_count')} judged page(s)"
        for c in judged
        if len(shas.get(c["card_id"], {})) != c.get("page_count")
    ] + _page_provenance_gaps(pages_cleaned_path, pages_path, {c["card_id"] for c in judged},
                              observations, reader)


def build(
    *,
    manifest_path: Path,
    bundle_path: Path,
    pages_path: Path,
    observations_path: Path,
    out_path: Path,
    pages_cleaned_path: Path | None = None,
    asr_diff_bundle_path: Path | None = None,
    reader: _AssetReader | None = None,
    stale_out: list[str] | None = None,
) -> dict:
    """Read the sources, write the coverage payload, return it.

    Pass the ``reader`` the verification pass will use so each chunked asset
    is reassembled once for the whole run. A card whose judged digest no
    longer matches its pages is dropped from the bundle before the payload
    is built, so it shows as unjudged and no verdict for bytes the judge did
    not read is published; its id is appended to ``stale_out``.
    """
    reader = reader or _AssetReader()
    observations = json.loads(observations_path.read_text(encoding="utf-8"))
    pages = reader.read(pages_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    bundle = reader.read(bundle_path)
    args = (
        pages,
        observations,
        # The same rendering the search payload uses; a missing or malformed
        # sidecar yields no text, so its card is not counted as described.
        observation_text_for(observed_card_ids(observations), observations_path.parent),
        _page_shas(pages_cleaned_path, reader)[0] if pages_cleaned_path else {},
        _asr_diff_status(asr_diff_bundle_path, pages) if asr_diff_bundle_path else {},
        load_review_record(),
    )
    doc = build_coverage(manifest, bundle, *args)
    stale = {c["card_id"] for c in doc["cards"] if c["status"] == "stale"}
    if stale:
        if stale_out is not None:
            stale_out.extend(sorted(stale))
        kept = [c for c in bundle["cards"] if c["card_id"] not in stale]
        doc = build_coverage(manifest, {**bundle, "cards": kept}, *args)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return doc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--pages", type=Path, default=DEFAULT_PAGES)
    parser.add_argument("--pages-cleaned", type=Path, default=DEFAULT_PAGES_CLEANED)
    parser.add_argument("--observations", type=Path, default=DEFAULT_OBSERVATIONS)
    parser.add_argument("--asr-diff-bundle", type=Path, default=DEFAULT_ASR_DIFF_BUNDLE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    reader = _AssetReader()
    stale_ids: list[str] = []
    doc = build(
        reader=reader, stale_out=stale_ids,
        manifest_path=args.manifest, bundle_path=args.bundle,
        pages_path=args.pages, pages_cleaned_path=args.pages_cleaned,
        observations_path=args.observations,
        out_path=args.out,
        asr_diff_bundle_path=args.asr_diff_bundle,
    )
    gaps = _verification_gaps(
        args.bundle, args.pages_cleaned, {c["card_id"]: c["status"] for c in doc["cards"]},
        args.pages, _observation_lookup(args.observations), reader,
    )
    if gaps:
        for gap in gaps:
            print(f"qc-coverage: digest verification unavailable: {gap}")
        print(f"qc-coverage: {len(gaps)} digest verification gap(s) -- failing the gate")
        return 1
    counts = ", ".join(f"{k} {v}" for k, v in doc["status_counts"].items())
    print(f"qc-coverage: {doc['total_cards']} cards ({counts}) → {args.out}")
    if doc["unverified_other"]:
        for card_id, reason in doc["unverified_other_reasons"].items():
            print(f"qc-coverage: unverified_other {card_id}: {reason}")
    if doc["bundle_missing_digests"]:
        print(
            "qc-coverage: clean-qc bundle has no judged_pages_digest field "
            "(pre-R7C.15) -- staleness check skipped, judged cards verified "
            "by page_count only."
        )
    for card_id in stale_ids:
        print(f"qc-coverage: WARN stale {card_id}: page content changed since the "
              "sweep; its verdict is dropped and the card shows as unjudged")
    if stale_ids:
        print(f"qc-coverage: WARN {len(stale_ids)} stale card(s) shown as unjudged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
