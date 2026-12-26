"""Embed pipeline: OCR pages → content-addressed vector file.

Reads every ``pages.jsonl`` whose card has a successful ``meta.json``,
batches the texts through a configurable embedder, and writes
``{out_root}/{model_id}/vectors.bin`` (contiguous float32 [N, D] little
endian) plus ``index.json`` (per-row card_id/page/text_sha/offset).

Idempotent: a row keyed by ``(card_id, page, model_id, text_sha)`` is
only embedded once across runs; an unchanged corpus is a no-op. When a
page's text does change, the fresh row supersedes the prior row for that
``(card_id, page)`` — ``index.json`` holds one row per page.

Each batch is saved before the next is bought, so an interrupted run keeps
what it paid for. An index that cannot be read stops the run before any call.

The cost cap is checked twice: against a chars/4 estimate before the run
starts, and against the tokens each batch was billed for as it goes. The run
stops once the billed spend reaches the cap, or before a batch whose worst case
(one token per byte) would pass it.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

from pursue_index import get_logger
from pursue_index.embed.publish import dedupe_latest_wins
from pursue_index.embed.spend import EmbedCap
from pursue_index.embed.store import (
    EmbedSummary,
    IndexRow,
    PageRow,
    iter_card_pages,
    load_existing_index,
    load_prior_index_rows,
    repair_store,
    without_current_vector,
    write_index,
)
from pursue_index.embed.vectors_file import (
    FLOAT_BYTES,
    VECTORS_NAME,
    trim_to_whole_vectors,
    vectors_to_bytes,
)
from pursue_index.embed.voyage import EmbedResult

log = get_logger(__name__)

DEFAULT_BATCH_SIZE = 64
# Voyage-3 sized at ~500 tokens/page average. Default cap pegged to the
# embed-stage plan's $1 per-invocation guardrail (override via flag).
DEFAULT_COST_CAP_USD = 1.0


class Embedder(Protocol):
    """Minimal contract any embedding adapter must satisfy.

    ``usd_per_million_tokens`` lets each adapter own the rate the pipeline
    uses for cost-cap math — Voyage and OpenAI charge different rates and
    silently using one for the other understates cost by ~2x.
    """

    model: str
    usd_per_million_tokens: float

    def embed_texts(
        self, texts: list[str], input_type: str = "document"
    ) -> EmbedResult: ...


def _batched(rows: list[PageRow], size: int) -> list[list[PageRow]]:
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def _estimate_cost_usd(rows: list[PageRow], usd_per_million_tokens: float) -> float:
    """Rough token count = chars / 4. Voyage docs cite this as a fine prior."""
    total_chars = sum(len(r.text) for r in rows)
    est_tokens = total_chars / 4.0
    return (est_tokens / 1_000_000.0) * usd_per_million_tokens


def _check_cost_cap(
    rows: list[PageRow], cost_cap_usd: float, usd_per_million_tokens: float
) -> float:
    est = _estimate_cost_usd(rows, usd_per_million_tokens)
    if est > cost_cap_usd:
        raise RuntimeError(
            f"Embed run aborted: estimated cost ${est:.2f} exceeds cap "
            f"${cost_cap_usd:.2f}. Re-run with --cost-cap-usd to override."
        )
    return est


def _check_batch(vectors: list[list[float]], pages: int, dim: int) -> None:
    """Raise unless there is one vector per page, each ``dim`` long.

    Pages and vectors are matched by position, so one missing number would give
    every page after it another page's vector, under a hash that says it is current.
    """
    lengths = sorted({len(v) for v in vectors})
    if dim == 0 or len(vectors) != pages or lengths != [dim]:
        raise RuntimeError(
            f"Embed run stopped: the embedder returned {len(vectors)} vectors of length "
            f"{lengths} for {pages} pages; expected one per page, each of length "
            f"{dim or 'at least 1'}. Nothing from this batch was saved; earlier batches "
            "were. Run again to continue."
        )


def _embed_new_rows(
    new_rows: list[PageRow],
    embedder: Embedder,
    batch_size: int,
    vectors_path: Path,
    index_path: Path,
    starting_dim: int,
    summary: EmbedSummary,
    augmented_by: dict[str, str] | None,
    cap: EmbedCap,
) -> None:
    """Embed ``new_rows``, saving each batch before the next one is bought.

    Each batch adds the tokens it was billed for (its worst case, one token per
    byte, if the embedder reports none), and the run stops once that reaches
    ``cap`` or the next batch could pass it.
    """
    dim = starting_dim
    for batch in _batched(new_rows, batch_size):
        cap.check(summary, batch)
        result = embedder.embed_texts([r.text for r in batch])
        cap.charge(summary, batch, result.total_tokens)
        if dim == 0 and result.vectors:
            dim = len(result.vectors[0])
        _check_batch(result.vectors, len(batch), dim)
        start = trim_to_whole_vectors(vectors_path, dim)
        index_rows = [
            IndexRow(
                card_id=page_row.card_id,
                page=page_row.page,
                text_sha=page_row.text_sha,
                offset=start + i * dim * FLOAT_BYTES,
            )
            for i, page_row in enumerate(batch)
        ]
        _persist(
            vectors_path, index_path, embedder.model, dim,
            vectors_to_bytes(result.vectors), index_rows, augmented_by=augmented_by,
        )
        summary.embedded += len(index_rows)
        summary.total_tokens += result.total_tokens


def _select_new_rows(
    ocr_dir: Path,
    index_path: Path,
    limit: int | None,
    only_cards: set[str] | None = None,
    obs_lookup: dict[tuple[str, int], str] | None = None,
) -> tuple[list[PageRow], list[PageRow], int]:
    """Walk OCR output and partition into (new, all, prior_dim).

    ``only_cards`` (the download worklist) scopes the walk to those card_ids before
    the new/seen partition, so a tranche run embeds only its new cards. ``None``
    embeds the whole OCR dir (the full-corpus escape hatch). ``obs_lookup``
    supplies our own vision text for image-only pages (see ``iter_card_pages``).
    """
    all_rows = iter_card_pages(ocr_dir, obs_lookup=obs_lookup)
    if only_cards is not None:
        all_rows = [r for r in all_rows if r.card_id in only_cards]
    seen, prior_dim = load_existing_index(index_path)
    new_rows = without_current_vector(all_rows, seen)
    if limit is not None:
        new_rows = new_rows[:limit]
    return new_rows, all_rows, prior_dim


def _persist(
    vectors_path: Path,
    index_path: Path,
    model_id: str,
    dim: int,
    new_bytes: bytes,
    new_index_rows: list[IndexRow],
    augmented_by: dict[str, str] | None = None,
) -> list[IndexRow]:
    """Append ``new_bytes`` to vectors, then rewrite ``index.json``.

    The index holds one row per ``(card_id, page)``. Because the store is
    keyed on ``(card_id, page, text_sha)``, a re-OCR'd page arrives as a new
    row rather than an update, so writing prior + new unfiltered would leave
    the superseded row in place and let retrieval cite a stale page-version.
    Prior and new rows are concatenated in store order and reduced
    latest-wins, which both supersedes the prior row for a re-embedded page
    and collapses duplicates an earlier run already accumulated.

    The vector bytes for superseded rows remain on disk (they're already
    appended at this point); only the index reference is removed.
    Compaction is a separate concern.

    The vectors are synced before the index names them, so an interrupt at any
    point leaves at worst unreferenced bytes.
    """
    with vectors_path.open("ab") as fh:
        fh.write(new_bytes)
        fh.flush()
        os.fsync(fh.fileno())

    prior_rows = load_prior_index_rows(index_path)
    all_index_rows = dedupe_latest_wins(
        prior_rows + new_index_rows, lambda r: (r.card_id, r.page)
    )

    # No augment resurrection: the alex-zhang42 augment corpus was retired
    # (2026-07-12); a run that doesn't explicitly pass ``augmented_by`` writes
    # none, rather than inheriting a retired dataset's stale provenance.
    write_index(index_path, model_id, dim, all_index_rows, augmented_by=augmented_by)
    return all_index_rows


def _resolve_rate(embedder: Embedder, override: float | None) -> float:
    """Pick the $/Mtok rate: explicit override wins, else adapter default."""
    return override if override is not None else embedder.usd_per_million_tokens


def _check_and_log_start(
    new_rows: list[PageRow],
    skipped: int,
    cost_cap_usd: float,
    rate: float,
    model_id: str,
) -> None:
    """Trip the cost cap and emit ``embed.run.start`` so spend is observable."""
    est = _check_cost_cap(new_rows, cost_cap_usd, rate)
    log.info(
        "embed.run.start",
        new_pages=len(new_rows),
        skipped=skipped,
        est_cost_usd=round(est, 4),
        usd_per_million_tokens=rate,
        model=model_id,
    )


def _handle_noop(
    index_path: Path,
    model_id: str,
    prior_dim: int,
    skipped: int,
    augmented_by: dict[str, str] | None,
) -> None:
    """No new rows path: ensure an index.json exists, log, return."""
    if not index_path.exists():
        write_index(
            index_path, model_id, prior_dim, [], augmented_by=augmented_by
        )
    log.info("embed.run.noop", skipped=skipped, model=model_id)


def _prepare_paths(out_root: Path, model_id: str) -> tuple[Path, Path]:
    """Ensure ``{out_root}/{model_id}/`` exists; return (vectors, index) paths."""
    out_dir = out_root / model_id
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / VECTORS_NAME, out_dir / "index.json"


def embed_run(
    ocr_dir: Path,
    out_root: Path,
    embedder: Embedder,
    batch_size: int = DEFAULT_BATCH_SIZE,
    limit: int | None = None,
    cost_cap_usd: float = DEFAULT_COST_CAP_USD,
    usd_per_million_tokens: float | None = None,
    augmented_by: dict[str, str] | None = None,
    only_cards: set[str] | None = None,
    obs_lookup: dict[tuple[str, int], str] | None = None,
) -> EmbedSummary:
    """Walk OCR output, embed new pages, append to vectors.bin + index.json.

    ``augmented_by`` records dataset/revision provenance into index.json (a
    format field retained for indexes written before the alex-zhang42 augment
    was retired on 2026-07-11). ``usd_per_million_tokens`` overrides the
    adapter's published rate for cost-cap math. ``only_cards`` (the
    worklist) scopes the run to those card_ids; ``None`` is full-corpus.
    ``obs_lookup`` supplies our own vision text for image-only pages so they
    embed instead of being dropped (see ``iter_card_pages``).
    """
    model_id = embedder.model
    vectors_path, index_path = _prepare_paths(out_root, model_id)
    new_rows, all_rows, prior_dim = _select_new_rows(
        ocr_dir, index_path, limit,
        only_cards=only_cards, obs_lookup=obs_lookup,
    )
    skipped = len(all_rows) - len(new_rows)
    summary = EmbedSummary(
        skipped=skipped, cards_seen=len({r.card_id for r in all_rows})
    )
    rate = _resolve_rate(embedder, usd_per_million_tokens)
    if new_rows:
        _check_and_log_start(new_rows, skipped, cost_cap_usd, rate, model_id)
    repair_store(index_path)
    if not new_rows:
        _handle_noop(index_path, model_id, prior_dim, skipped, augmented_by)
        return summary

    _embed_new_rows(
        new_rows, embedder, batch_size, vectors_path, index_path, prior_dim,
        summary, augmented_by, EmbedCap(cost_cap_usd, rate),
    )
    log.info("embed.run.done", embedded=summary.embedded, model=model_id)
    return summary
