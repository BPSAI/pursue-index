"""NASA NTRS metadata search as a provenance source for unresolved NASA cards.

NTRS (the NASA Technical Reports Server) publishes metadata for NASA documents,
including when each record was distributed. For the NASA cards the coverage
report leaves unresolved, this stage searches NTRS by title and, where a record
is the same document by title, compares its date with the card's own PURSUE
release date (spec §5).

What it will and will not say:

* **A positive claim needs a strictly earlier date.** A matching record counts
  only if its established date is before the card's ``release_date``. The date
  is NTRS ``distributionDate`` (``ntrs_distribution_date``), falling back to
  ``created`` (``ntrs_created_date``). ``publicationDate`` is the *document's*
  own date — Apollo-era transcripts carry 1969 — never when a copy became
  public, so it is never used.
* **The tier is** ``content_previously_published``. A title match shows the
  content is public, not that this specific record was (spec §6c).
* **Everything else is a search record.** A match dated on or after the release
  is evidence that every located copy post-dates it; no match is a search that
  found no copy. Neither is a statement about novelty, and absence of a prior
  release stays unestablished.

A result is kept across manifest changes while its card is unchanged
(:mod:`pursue_index.ntrs_record`), so a run searches only new or changed cards.

Pure matching and claim rules over an already-fetched response, plus a thin CLI:
``python -m pursue_index.ntrs_source``.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from pursue_index.atomic_text import write_text_atomic
from pursue_index.catalogue_dates import card_release_date
from pursue_index.catalogue_load import load_catalogue
from pursue_index.ntrs_fetch import NtrsFetcher, NtrsFetchError, default_get, load_ntrs_hosts
from pursue_index.ntrs_match import (
    MATCH_THRESHOLD,
    MIN_SHARED_TOKENS,
    matched_copies,
    normalize_query,
    title_matches,
    token_set_ratio,
    utc_today,
)
from pursue_index.ntrs_record import (
    RESULT_CLAIM,
    RESULT_NO_COPY,
    RESULT_NO_RELEASE_DATE,
    RESULT_NOT_SEARCHED,
    RESULT_POST_DATING,
    RESULT_UNDATED,
    SOURCE_LABEL,
    CardSearch,
    card_identity,
    carry_forward,
)
from pursue_index.paths import repo_root as _resolve_repo_root
from pursue_index.provenance import ProvenanceTier
from pursue_index.provenance_report import build_report
from pursue_index.resolved_claim import ResolutionSource, ResolvedClaim
from pursue_index.row_key import file_part, row_keys
from pursue_index.source_index import SourceEntry

__all__ = [
    "MATCH_THRESHOLD",
    "MIN_SHARED_TOKENS",
    "OUTPUT_PATH",
    "SCHEMA",
    "CardSearch",
    "build_output",
    "evaluate_card",
    "main",
    "normalize_query",
    "run_searches",
    "title_matches",
    "token_set_ratio",
    "unresolved_nasa_rows",
    "write_output",
]

OUTPUT_PATH = Path("data") / "provenance" / "ntrs-claims.json"
SCHEMA = "ntrs-claims/v2"


def evaluate_card(
    card: dict[str, Any], response: dict[str, Any], searched_date: date, row_key: str
) -> CardSearch:
    """Turn one search response into the card's claim or search record."""
    card_id = str(card.get("card_id") or "") or file_part(row_key)
    query = normalize_query(str(card.get("title") or ""))
    copies = matched_copies(str(card.get("title") or ""), response)
    rows = tuple(c.to_dict() for c in copies)

    def record(result: str, claim: ResolvedClaim | None = None) -> CardSearch:
        return CardSearch(card_id, query, searched_date, result, claim, rows, row_key, identity=card_identity(card))

    if not copies:
        return record(RESULT_NO_COPY)
    released = card_release_date(card)
    if released is None:
        return record(RESULT_NO_RELEASE_DATE)
    prior = [c for c in copies if c.established is not None and c.established < released]
    if prior:
        best = min(prior, key=lambda c: (c.established, c.ntrs_id))  # type: ignore[type-var]
        claim = ResolvedClaim(
            card_id=card_id,
            row_key=row_key,
            tier=ProvenanceTier.CONTENT_PREVIOUSLY_PUBLISHED,
            source=ResolutionSource.NTRS_METADATA,
            identifier_kind="ntrs_citation_id",
            identifier_value=best.ntrs_id,
            artifact_url=best.url,
            established_date=best.established,
            date_basis=best.basis,
        )
        return record(RESULT_CLAIM, claim)
    if any(c.established is not None for c in copies):
        return record(RESULT_POST_DATING)
    return record(RESULT_UNDATED)


def unresolved_nasa_rows(
    manifest: dict[str, Any], catalogue: Sequence[SourceEntry] = ()
) -> list[tuple[str, dict[str, Any]]]:
    """The NASA rows the coverage report leaves unresolved, as (row_key, card), in manifest order."""
    report = build_report(manifest, catalogue)
    wanted = {o.row_key for o in report.unresolved_rows() if o.agency.strip().casefold() == "nasa"}
    cards = manifest.get("cards", [])
    return [(key, card) for key, card in zip(row_keys(cards), cards, strict=True) if key in wanted]


def run_searches(
    manifest: dict[str, Any],
    fetcher: NtrsFetcher,
    searched_date: date,
    catalogue: Sequence[SourceEntry] = (),
    kept: Mapping[str, CardSearch] | None = None,
) -> list[CardSearch]:
    """Search NTRS once per source file with an unresolved NASA row. A fetch abort propagates.

    ``kept`` are earlier results that still hold, by ``row_key``: they are returned in
    their place and their rows are not searched.

    Rows sharing a file (``file_key_of``) are one document, so the first row's request
    is made once per distinct query and its response is fanned out to the rows of the
    file that ask the same thing: each row evaluates it against its own card, and every
    row after the first on that query says so in
    ``search_shared_from`` (the row whose request it is). A row whose title is empty
    after normalisation makes no request.
    """
    searches: list[CardSearch] = []
    responses: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
    kept = kept or {}
    wanted = dict(unresolved_nasa_rows(manifest, catalogue))
    for key in row_keys(manifest.get("cards", [])):
        if key in kept:
            searches.append(kept[key])
            continue
        if key not in wanted:
            continue
        card = wanted[key]
        query = normalize_query(str(card.get("title") or ""))
        card_id = str(card.get("card_id") or "")
        if not query:
            searches.append(
                CardSearch(
                    card_id or file_part(key), query, searched_date, RESULT_NOT_SEARCHED,
                    row_key=key, identity=card_identity(card),
                )
            )
            continue
        file = card_id or file_part(key)
        shared_from = ""
        slot = (file, query)
        if slot in responses:
            shared_from = responses[slot][0]
        else:
            responses[slot] = (key, fetcher.search(query))
        search = evaluate_card(card, responses[slot][1], searched_date, key)
        searches.append(replace(search, search_shared_from=shared_from))
    return searches


def build_output(
    manifest: dict[str, Any], searches: Sequence[CardSearch], fetch_counts: dict[str, Any], unsearched: int = 0
) -> dict[str, Any]:
    """The tracked artifact: the claims, and the record of every search.

    ``fetch_counts`` are the last networked run's; ``unsearched`` counts the unresolved
    NASA rows still without a result, which only the offline carry leaves behind.
    """
    claims = [s.claim for s in searches if s.claim is not None]
    return {
        "schema": SCHEMA,
        "source": SOURCE_LABEL,
        "corpus_manifest_url": manifest.get("source_url"),
        "csv_sha256": manifest.get("csv_sha256"),
        "card_row_count": len(manifest.get("cards", [])),
        "searched_row_count": len(searches),
        "unsearched_row_count": unsearched,
        "fetch": fetch_counts,
        "result_counts": dict(sorted(Counter(s.result for s in searches).items())),
        "claim_count": len(claims),
        "claims": [c.to_dict() for c in claims],
        "searches": [s.to_dict() for s in searches],
    }


def write_output(repo_root: Path, output: dict[str, Any]) -> Path:
    """Write the artifact under ``repo_root`` atomically and return its path.

    It goes to a temp file in the same directory, then ``os.replace``; on any
    failure the previous file is untouched and no temp file is left.
    """
    out_path = repo_root / OUTPUT_PATH
    write_text_atomic(out_path, json.dumps(output, indent=2) + "\n")
    return out_path


def _kept_results(repo_root: Path, manifest: dict[str, Any]) -> dict[str, CardSearch]:
    path = repo_root / OUTPUT_PATH
    return carry_forward(json.loads(path.read_text()), manifest) if path.exists() else {}


def run(repo_root: Path, fetcher: NtrsFetcher, searched_date: date, refresh: bool = False) -> int:
    """Search new or changed cards (every card with ``refresh``), write the artifact, report.

    Any abort writes nothing.
    """
    manifest = json.loads((repo_root / "data" / "manifests" / "latest.json").read_text())
    catalogue = load_catalogue(repo_root)
    kept = {} if refresh else _kept_results(repo_root, manifest)
    try:
        searches = run_searches(manifest, fetcher, searched_date, catalogue.entries, kept)
    except NtrsFetchError as exc:
        kept = "; previous file kept" if (repo_root / OUTPUT_PATH).exists() else ""
        print(f"ntrs-source: aborted — {exc}\n  fetch: {fetcher.fetch_counts()}\n  nothing written{kept}")
        return 1
    out_path = write_output(repo_root, build_output(manifest, searches, fetcher.fetch_counts()))
    claims = sum(1 for s in searches if s.claim is not None)
    print(f"ntrs-source: {len(searches) - len(kept)} card(s) searched, {len(kept)} earlier result(s) kept, {claims} claim(s)")
    print(f"  fetch: {fetcher.fetch_counts()}\n  wrote {out_path.relative_to(repo_root)}")
    return 0


def main(refresh: bool = False) -> int:
    """CLI: search NTRS metadata for unresolved NASA cards → the tracked artifact."""
    repo_root = _resolve_repo_root()
    try:
        hosts = load_ntrs_hosts(repo_root)
    except NtrsFetchError as exc:
        print(f"ntrs-source: aborted — {exc}")
        return 1
    return run(repo_root, NtrsFetcher(get=default_get, hosts=hosts), utc_today(), refresh)


if __name__ == "__main__":
    raise SystemExit(main())
