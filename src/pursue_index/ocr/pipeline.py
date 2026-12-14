"""OCR pipeline: PDF → per-page text + confidence.

Per PDF, ``settings.ocr_dir/{card_id}/`` contains ``pages.jsonl`` (one
``{page, text, confidence, engine}`` per page) and ``meta.json`` (status,
engine, pdf hash/size, timestamps). Idempotent: a card with
``meta.json["status"] == "ok"`` is skipped on re-runs (use ``force=True``
to override). ``pages.jsonl`` is replaced only when every page succeeded; a
failed card keeps the one it had, and the ``pdf_sha256`` recorded with it.

The ``ocr_image`` seam is engine-agnostic — the LLM adapter (``ocr/llm.py``,
Sonnet 4.6 vision) and the dots.mocr backstop (``ocr/dots.py``) plug into the
same shape as the retired Tesseract/Surya adapters. The operated engine is
``engine="llm-dots"``: Sonnet per page, with a per-page dots.mocr fallback
when Anthropic's output filter 400s a page.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytesseract
from pdf2image import convert_from_path, pdfinfo_from_path
from PIL import Image

from pursue_index import get_logger
from pursue_index.config import settings
from pursue_index.download.downloader import asset_path_for
from pursue_index.ocr import auto as ocr_auto
from pursue_index.ocr import batch as ocr_batch
from pursue_index.ocr import dots as ocr_dots
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.ocr import runners as ocr_runners
from pursue_index.ocr import surya as ocr_surya
from pursue_index.ocr.budget import OcrBudget
from pursue_index.ocr.card_meta import digest_pdf, is_done, recorded_pdf_sha, write_meta
from pursue_index.scrape.types import CardMetadata, Manifest

log = get_logger(__name__)

EngineName = str
# The operated engine: Sonnet 4.6 vision per page + local dots.mocr as the
# content-filter (HTTP 400) backstop. Default here so an unset/invalid
# PURSUE_OCR_ENGINE can't silently run a retired engine (tesseract/surya/auto).
DEFAULT_ENGINE: EngineName = "llm-dots"


def rasterize_pdf(path: Path, dpi: int) -> Iterator[Image.Image]:
    """Yield one PIL Image per PDF page, rendered at ``dpi`` DPI.

    Renders pages one at a time via ``first_page``/``last_page`` instead of a
    single whole-document ``convert_from_path`` call — that call renders every
    page into memory before returning, so memory scaled with document length
    (Release 7 hit 40.9 GB peak RSS on a 298-page document). Reading the page
    count up front keeps at most one rendered page live per call.
    """
    page_count = pdfinfo_from_path(str(path))["Pages"]
    img: Image.Image | None = None
    for page_num in range(1, page_count + 1):
        img = None  # drop the previous page before rendering the next one
        img = convert_from_path(
            str(path), dpi=dpi, first_page=page_num, last_page=page_num
        )[0]
        yield img


def ocr_image(img: Image.Image) -> tuple[str, float]:
    """Return ``(text, mean_word_confidence)`` for a single page image."""
    text = pytesseract.image_to_string(img)
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    confidences = [int(c) for c in data["conf"] if str(c) != "-1"]
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return text, mean_conf


def card_ocr_dir(card: CardMetadata) -> Path:
    """Where this card's OCR artifacts live."""
    return settings.ocr_dir / card.card_id


def _engine_ocr_image(engine: EngineName, budget: OcrBudget | None = None):  # type: ignore[no-untyped-def]
    """Look up the ``ocr_image(img) -> (text, conf)`` callable for ``engine``.

    Indirected via module attribute reads so tests can monkeypatch the
    underlying seams (``ocr_pipeline.ocr_image`` / ``ocr_surya.ocr_image``
    / ``ocr_llm.ocr_image``).
    """
    if engine == "surya":
        return lambda img: ocr_surya.ocr_image(img)
    if engine == "tesseract":
        return lambda img: ocr_image(img)
    if engine == "llm":
        return ocr_runners.llm_reader(budget)
    if engine == "dots":
        return lambda img: ocr_dots.ocr_image(img)
    raise ValueError(f"Unknown OCR engine: {engine!r}")


def _rasterize(path: Path, dpi: int):  # type: ignore[no-untyped-def]
    """Indirected so tests can monkeypatch ``ocr_pipeline.rasterize_pdf``."""
    return rasterize_pdf(path, dpi)


def _run_engine(
    pdf_path: Path,
    pages_path: Path,
    dpi: int,
    engine: EngineName | None = None,
    primary_engine: EngineName | None = None,
    pool: ocr_pooled.PagePool | None = None,
    budget: OcrBudget | None = None,
) -> tuple[int, str | None]:
    """Write pages.jsonl from the engine. Returns (page_count, error_or_None)."""
    engine = resolve_engine(engine)
    if pool is not None and engine in ocr_pooled.POOLED_ENGINES:
        return ocr_pooled.run_pooled(pdf_path, pages_path, dpi, engine, pool, budget)
    if engine == "auto":
        chosen_primary = ocr_auto.resolve_primary_engine(primary_engine)
        run_primary = _engine_ocr_image(chosen_primary, budget)
        return ocr_runners.run_auto_engine(
            pdf_path, pages_path, dpi, chosen_primary, run_primary, _rasterize, budget
        )
    if engine == "llm-dots":
        return ocr_runners.run_llm_dots_fallback(
            pdf_path, pages_path, dpi, _rasterize, budget
        )
    run_ocr = _engine_ocr_image(engine, budget)
    return ocr_runners.run_single_engine(
        pdf_path, pages_path, dpi, engine, run_ocr, _rasterize
    )


def _resolve_meta_engine(engine: EngineName, primary_engine: EngineName | None) -> str:
    """Pick the ``meta.json`` ``engine`` value based on the run mode."""
    if engine != "auto":
        return engine
    chosen_primary = ocr_auto.resolve_primary_engine(primary_engine)
    return ocr_auto.auto_meta_engine(chosen_primary)


def _build_meta(
    card: CardMetadata,
    engine: EngineName,
    primary_engine: EngineName | None,
    pdf_digest: tuple[str, int],
    page_count: int,
    started_at: datetime,
    finished_at: datetime,
    error: str | None,
) -> dict[str, object]:
    meta: dict[str, object] = {
        "card_id": card.card_id,
        "engine": _resolve_meta_engine(engine, primary_engine),
        "status": "ok" if error is None else "failed",
        "page_count": page_count,
        "pdf_sha256": pdf_digest[0],
        "pdf_bytes": pdf_digest[1],
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "duration_s": (finished_at - started_at).total_seconds(),
    }
    if error is not None:
        meta["error"] = error
    return meta


def ocr_card(
    card: CardMetadata,
    pdf_path: Path,
    out_dir: Path,
    dpi: int = 300,
    engine: EngineName | None = None,
    force: bool = False,
    primary_engine: EngineName | None = None,
    pool: ocr_pooled.PagePool | None = None,
    budget: OcrBudget | None = None,
) -> bool:
    """Run OCR over a PDF; write pages.jsonl + meta.json. Idempotent.

    Returns ``True`` if OCR ran (success or failure), ``False`` if skipped.
    The ``engine`` selects which adapter runs; the default resolves to
    ``PURSUE_OCR_ENGINE`` → the operated ``"llm-dots"`` (Sonnet 4.6 vision +
    local dots.mocr content-filter backstop). ``"llm"``/``"dots"`` run those
    halves standalone; ``"tesseract"``/``"surya"``/``"auto"`` are retired
    (adapters kept for reproducibility, not operated).

    ``force=True`` bypasses the ``meta.json`` idempotency check so a card
    with existing OCR output is re-processed. ``primary_engine`` only
    applies when ``engine="auto"``. With a ``pool``, the API-backed engines
    run this card's pages through it; without one, pages run one at a time.
    A card that needs a request once ``budget`` is used up fails.
    """
    engine = resolve_engine(engine)
    if not force and is_done(out_dir):
        log.info("ocr.skip.done", card_id=card.card_id)
        return False
    if not pdf_path.exists():
        log.warning("ocr.skip.missing_pdf", card_id=card.card_id, path=str(pdf_path))
        return False

    out_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(UTC)
    log.info("ocr.start", card_id=card.card_id, path=str(pdf_path), engine=engine)

    pdf_digest = digest_pdf(pdf_path)
    page_count, error = _run_engine(
        pdf_path, out_dir / "pages.jsonl", dpi, engine, primary_engine, pool, budget
    )
    meta = _build_meta(
        card, engine, primary_engine, pdf_digest, page_count,
        started_at, datetime.now(UTC), error,
    )
    if error is not None:
        log.error("ocr.fail", card_id=card.card_id, error=error)
        # The new bytes were not read in full. Keeping the earlier sha leaves
        # the card in the bytes-changed scope (``ingest_scope``) until they are.
        meta["pdf_sha256"] = recorded_pdf_sha(out_dir) or pdf_digest[0]
    write_meta(out_dir / "meta.json", meta)

    log.info("ocr.done", card_id=card.card_id, pages=page_count, status=meta["status"])
    return True


def _resolve_default_engine() -> EngineName:
    """``PURSUE_OCR_ENGINE`` → engine name."""
    cfg = settings.ocr_engine
    return cfg if cfg in ("surya", "tesseract", "llm", "dots", "llm-dots", "auto") else DEFAULT_ENGINE


def resolve_engine(engine: EngineName | None) -> EngineName:
    """The engine a run uses: the one asked for, or the configured default."""
    return engine or _resolve_default_engine()


def _concurrency_for(engine: EngineName) -> int:
    """Engine-aware concurrency. LLM/auto parallelize via ``PURSUE_OCR_LLM_CONCURRENCY``
    (default 48 — the operated value, verified in logs before spend); surya stays at 1
    (single GPU can't truly parallelize); tesseract caps at cpu_count."""
    if engine in ("llm", "auto", "llm-dots"):
        # llm-dots: llm calls parallelize like llm; the rare dots fallback
        # runs one page at a time (``PagePool.hand_off``), so card-level
        # concurrency is safe. Default matches the operated `--concurrency 48`
        # config; PURSUE_OCR_LLM_CONCURRENCY env var still wins for testing.
        return int(os.getenv("PURSUE_OCR_LLM_CONCURRENCY", "48"))
    if engine in ("surya", "dots"):
        # surya: single GPU. dots: a single persistent GPU worker with one
        # stdin/stdout channel — concurrent calls would interleave and corrupt
        # the line protocol.
        return 1
    return min(4, os.cpu_count() or 1)


async def ocr_all(
    manifest: Manifest,
    engine: EngineName | None = None,
    force: bool = False,
    concurrency: int | None = None,
    page_concurrency: int | None = None,
    budget: OcrBudget | None = None,
) -> None:
    """OCR every PDF card in the manifest with bounded concurrency.

    ``concurrency`` is how many cards are open at once. Unset, tesseract caps at
    ``min(4, cpu_count)``; surya stays at 1 (single GPU); LLM/auto default to
    ``PURSUE_OCR_LLM_CONCURRENCY`` (=48, the operated value).
    ``page_concurrency`` is how many pages the API-backed engines have in flight
    across all open cards; unset, it is ``settings.page_concurrency``. The other
    engines run one page per open card.
    ``force=True`` re-OCRs cards even if their ``meta.json`` says ``status=ok``.
    ``budget`` (``budget.budget_for``) caps what the whole run may spend. Once it
    is used up no request is sent: cards whose pages are all cached still finish,
    and the rest fail. Without one, spend is not limited.

    Raises ``MissingAPIKeyError`` before opening any card if the engine needs a
    key and none is set, and ``OcrBatchError`` after the last card if any failed.
    """
    chosen = resolve_engine(engine)
    pdf_cards = [c for c in manifest.cards if c.asset_type == "PDF"]
    if pdf_cards:
        ocr_batch.require_credentials(chosen)
    resolved_concurrency = concurrency if concurrency is not None else _concurrency_for(chosen)
    pool = ocr_pooled.pool_for(chosen, page_concurrency)
    log.info(
        "ocr.start_all",
        pdf_cards=len(pdf_cards),
        engine=chosen,
        force=force,
        concurrency=resolved_concurrency,
        page_concurrency=pool.limit if pool else None,
    )

    def one_card(card: CardMetadata) -> bool:
        pdf_path = asset_path_for(card)
        if pdf_path is None:
            log.warning("ocr.skip.no_path", card_id=card.card_id)
            return False
        return ocr_card(
            card, pdf_path, card_ocr_dir(card), settings.ocr_dpi, chosen, force,
            pool=pool, budget=budget,
        )

    failed = await ocr_batch.run_cards(
        pdf_cards, one_card, card_ocr_dir, resolved_concurrency, pool, budget
    )
    log.info(
        "ocr.done_all",
        **ocr_runners.done_all_summary(len(pdf_cards), chosen, ocr_runners.peak_rss_mb()),
    )
    if failed:
        raise ocr_batch.OcrBatchError(failed)
