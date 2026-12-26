"""On-disk format for the embedding stage.

Splits the I/O details out of ``pipeline.py``: the JSON index and the
OCR-output walker. The pipeline orchestrates; this module owns the index, and
``vectors_file.py`` the binary vector file beside it.
"""

from __future__ import annotations

import hashlib
import json
import stat
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.atomic_text import write_text_atomic
from pursue_index.embed.image_observations import observation_only_pages
from pursue_index.embed.vectors_file import (
    FLOAT_BYTES,
    VECTORS_NAME,
    EmbedStoreError,
    check_vectors,
    record_vectors,
    restore_advice,
    trim_to_whole_vectors,
)
from pursue_index.page_rows import latest_per_page

log = get_logger(__name__)


@dataclass
class PageRow:
    card_id: str
    page: int
    text: str
    text_sha: str


@dataclass
class IndexRow:
    card_id: str
    page: int
    text_sha: str
    offset: int
    # Vestigial on-disk format field. It once marked rows hashed against the
    # retired alex-zhang42 IMAGE-DESCRIPTIONS augment (retired 2026-07-11) so
    # the build/publish dedupe could keep the augmented sibling. No new row is
    # ever augmented now; the field and the dedupe it drives are retained only
    # to correctly READ any index still carrying augmented rows from before the
    # retirement, and default to False.
    augmented: bool = False


@dataclass
class EmbedSummary:
    """Counters returned to the CLI / caller after a run.

    Note: an earlier version of this dataclass carried a ``pages`` field that
    held the entire post-run index (prior + new). It was never read by any
    caller and grew linearly with the corpus, so it's been dropped. If a
    future caller wants the rows, ``store.load_prior_index_rows`` reads them
    from disk on demand.
    """

    embedded: int = 0
    skipped: int = 0
    total_tokens: int = 0
    spent_usd: float = 0.0  # billed tokens at the run's rate; the cap reads it
    cards_seen: int = 0


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def iter_card_pages(
    ocr_dir: Path,
    obs_lookup: dict[tuple[str, int], str] | None = None,
) -> list[PageRow]:
    """Walk OCR output, yielding ok-status pages in deterministic order.

    ``obs_lookup`` (see ``image_observations.load_observation_text``) supplies
    our own vision-pass text for genuinely image-only pages, and does so on two
    paths. Within an OCR'd card, a page whose base OCR is empty takes that text
    instead of being dropped. A card with no OCR output at all — an image card,
    which has no document to read — is emitted from the lookup alone, since the
    walk below can never reach it and the observation text is the whole of its
    searchable content.
    """
    rows: list[PageRow] = []
    ocr_card_ids: set[str] = set()
    for card_dir in sorted(ocr_dir.iterdir()) if ocr_dir.exists() else []:
        if not card_dir.is_dir():
            continue
        meta_path = card_dir / "meta.json"
        pages_path = card_dir / "pages.jsonl"
        if not meta_path.exists():
            continue
        # A card with a meta.json is a document, whatever its OCR status, so it
        # must not be emitted below from its observations alone: they would
        # replace its pages' vectors.
        ocr_card_ids.add(card_dir.name)
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if meta.get("status") != "ok" or not pages_path.exists():
            continue
        rows.extend(
            _read_card_pages(
                card_dir.name, pages_path, obs_lookup=obs_lookup
            )
        )
    rows.extend(_observation_only_rows(obs_lookup, ocr_card_ids))
    return rows


def _observation_only_rows(
    obs_lookup: dict[tuple[str, int], str] | None, ocr_card_ids: set[str]
) -> list[PageRow]:
    """Page rows for cards whose only searchable text is an observation."""
    return [
        PageRow(card_id=card_id, page=page, text=text, text_sha=text_sha(text))
        for card_id, page, text in observation_only_pages(obs_lookup, ocr_card_ids)
    ]


def _read_card_pages(
    card_id: str,
    pages_path: Path,
    *,
    obs_lookup: dict[tuple[str, int], str] | None = None,
) -> list[PageRow]:
    """Yield non-empty PageRows. Pages with empty/whitespace-only text are
    dropped — Voyage rejects empty input strings with HTTP 400, and pages
    with no readable OCR content (near-blank scans the LLM marked
    ``[ILLEGIBLE]`` only, or simply blank) wouldn't contribute useful
    retrieval signal anyway.

    Exception: when ``obs_lookup`` carries our own vision-pass text for an
    empty-OCR page (a genuinely image-only page — a photograph, illustration,
    or blank archival cover), that text becomes the page's content instead of
    the page being dropped. This is the only searchable text such pages have.

    A page that has several rows yields one, chosen as the search payload
    chooses it, so a page has one current text for its vector to match.
    """
    rows: list[PageRow] = []
    with pages_path.open(encoding="utf-8") as fh:
        page_rows = [json.loads(line) for line in fh if line.strip()]
    for row in latest_per_page(page_rows, card_id):
        text = row.get("text", "") or ""
        page = int(row["page"])
        if not text.strip():
            obs = obs_lookup.get((card_id, page)) if obs_lookup else None
            if not obs:
                continue
            text = obs
        rows.append(
            PageRow(card_id=card_id, page=page, text=text, text_sha=text_sha(text))
        )
    return rows


def _read_index(index_path: Path) -> tuple[dict[str, Any], int, list[IndexRow]]:
    """``(payload, dim, rows)`` from the index, or empties if there is none.

    An index that exists but cannot be read is an error, never an empty one:
    treating it as empty would buy every vector in the corpus again.
    """
    if not index_path.exists():
        return {}, 0, []
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
        dim = int(payload["dim"])
        if not isinstance(payload["pages"], list):
            raise TypeError("pages is not a list")
        rows = [
            IndexRow(
                card_id=r["card_id"],
                page=int(r["page"]),
                text_sha=r["text_sha"],
                offset=int(r["offset"]),
                augmented=bool(r.get("augmented", False)),
            )
            for r in payload["pages"]
        ]
        if dim < 0 or (rows and dim == 0):
            raise ValueError(f"dim is {dim}")
        if "vectors" in payload:
            recorded = payload["vectors"]
            payload["vectors"] = {
                "bytes": int(recorded["bytes"]), "sha256": recorded["sha256"]
            }
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise EmbedStoreError(
            f"embed index {index_path} exists but cannot be read "
            f"({type(exc).__name__}: {exc}). {restore_advice(index_path)}"
        ) from exc
    return payload, dim, rows


def _rows_with_vectors(
    index_path: Path, payload: dict[str, Any], dim: int, rows: list[IndexRow]
) -> list[IndexRow]:
    """The rows whose offset names a whole vector in ``vectors.bin``.

    A row past the last whole vector lost its bytes. A row off a vector boundary
    was appended after a partial vector, and readers, which address the file as
    an ``[N, dim]`` array, would give it another page's numbers. Both are dropped,
    so their pages count as not embedded.

    Raises ``EmbedStoreError`` if the file is missing or is not the one the index
    recorded. So rows past the end are only dropped from an index written before
    it recorded its vector file.
    """
    if not rows:
        return []
    stride = dim * FLOAT_BYTES
    size = check_vectors(index_path, payload.get("vectors"))
    return [r for r in rows if r.offset % stride == 0 and 0 <= r.offset <= size - stride]


def load_existing_index(
    index_path: Path,
) -> tuple[dict[tuple[str, int, str], int], int]:
    """Return ``(seen_keys -> offset, dim)`` from an existing index, or empty.

    ``text_sha`` is the hash of the text a row's vector was built from. Where an
    older index holds several rows for a page, only the last one counts: it is
    the one that gets published. Rows without a whole vector do not count.
    Raises ``EmbedStoreError`` if the index exists but cannot be read, or does not
    belong to the ``vectors.bin`` beside it.
    """
    payload, dim, rows = _read_index(index_path)
    kept = _rows_with_vectors(index_path, payload, dim, rows)
    latest = {(r.card_id, r.page): r for r in kept}
    return {(*page, r.text_sha): r.offset for page, r in latest.items()}, dim


def repair_store(index_path: Path) -> None:
    """Make the index and ``vectors.bin`` agree before anything is appended.

    The rows ``load_existing_index`` ignored are removed from the index on disk.
    That must happen before the first append: new vectors land where the missing
    ones were, and a row left behind would then point at another page's vector.
    Every removed page is embedded again, by this run or, if it is outside this
    run's scope, by a later one. Before a first index there is no ``dim`` to
    measure by, so the pipeline trims again once a batch has told it.
    """
    payload, dim, rows = _read_index(index_path)
    if dim == 0:
        return
    kept = _rows_with_vectors(index_path, payload, dim, rows)
    if len(kept) != len(rows):
        log.warning(
            "embed.store.rows_dropped", path=str(index_path), dropped=len(rows) - len(kept)
        )
        payload.update(n=len(kept), pages=[_index_row_to_dict(r) for r in kept])
        _replace_index(index_path, payload, dim)
    trim_to_whole_vectors(index_path.with_name(VECTORS_NAME), dim)


def without_current_vector(
    rows: list[PageRow], seen: dict[tuple[str, int, str], int]
) -> list[PageRow]:
    """The pages whose vector is missing or was built from other text."""
    return [r for r in rows if (r.card_id, r.page, r.text_sha) not in seen]


def load_prior_index_rows(index_path: Path) -> list[IndexRow]:
    return _read_index(index_path)[2]


def write_index(
    index_path: Path,
    model_id: str,
    dim: int,
    rows: list[IndexRow],
    *,
    augmented_by: dict[str, str] | None = None,
) -> None:
    """Replace the index.json sidecar atomically. ``augmented_by`` is included only when a
    run explicitly passes it (external-context provenance). The alex-zhang42
    image-tag augmentation that once set it was retired 2026-07-12; runs no
    longer resurrect a prior index's block, so a plain run writes none.
    """
    payload: dict[str, Any] = {
        "model_id": model_id,
        "dim": dim,
        "n": len(rows),
        "created_at": datetime.now(UTC).isoformat(),
        "pages": [_index_row_to_dict(r) for r in rows],
    }
    if augmented_by is not None:
        payload["augmented_by"] = augmented_by
    _replace_index(index_path, payload, dim)


def _replace_index(index_path: Path, payload: dict[str, Any], dim: int) -> None:
    """Write the index atomically, recording the vector file it now belongs to.

    An existing index keeps its file mode; a new one gets the default.
    """
    payload.pop("vectors", None)
    recorded = record_vectors(index_path.with_name(VECTORS_NAME), dim)
    if recorded is not None:
        payload["vectors"] = recorded
    mode = stat.S_IMODE(index_path.stat().st_mode) if index_path.exists() else 0o644
    write_text_atomic(index_path, json.dumps(payload, indent=2), mode=mode)


def _index_row_to_dict(r: IndexRow) -> dict[str, object]:
    """Per-row JSON shape. ``augmented`` is omitted when False to keep the
    on-disk shape backward-compatible with un-augmented runs.
    """
    out: dict[str, object] = {
        "card_id": r.card_id,
        "page": r.page,
        "text_sha": r.text_sha,
        "offset": r.offset,
    }
    if r.augmented:
        out["augmented"] = True
    return out
