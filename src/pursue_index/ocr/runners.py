"""Per-page engine runners that write a card's ``pages.jsonl``.

Split out of ``pipeline.py`` to keep the orchestration module under the
function-count limit. The runners take a callable resolved by
``pipeline._engine_ocr_image`` so tests can monkeypatch the engine seams
(``ocr_pipeline.ocr_image`` / ``ocr_surya.ocr_image`` / ``ocr_llm.ocr_image``)
without touching this module.
"""

from __future__ import annotations

import functools
import json
import os
import resource
import shutil
import uuid
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from PIL import Image

from pursue_index import get_logger
from pursue_index.config import settings
from pursue_index.ocr import auto as ocr_auto
from pursue_index.ocr import dots as ocr_dots
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr.budget import OcrBudget
from pursue_index.ocr.llm import ContentFilterError

log = get_logger(__name__)

OCRFn = Callable[[Image.Image], tuple[str, float]]
PageIter = Callable[[Path, int], Iterable[Image.Image]]


def _row_provenance(engine: str) -> dict[str, str]:
    """Extra identity fields for one OCR row, keyed by which engine produced it.

    An ``llm`` row gets the resolved model id (``settings.ocr_llm_model`` read
    at write time, so a provider override mid-run is captured rather than
    reconstructed later from current settings); a ``dots`` row gets the
    dots.mocr build identifier. The retired engines (tesseract/surya) carry
    neither — there is no "operated model" concept for them to drift against.
    """
    if engine == "llm":
        return {"model": settings.ocr_llm_model}
    if engine == "dots":
        return {"engine_version": ocr_dots.engine_version()}
    return {}


def _row(page_idx: int, result: tuple[str, float], engine: str) -> dict[str, object]:
    text, conf = result
    return {
        "page": page_idx,
        "text": text,
        "confidence": conf,
        "engine": engine,
        **_row_provenance(engine),
    }


def llm_reader(budget: OcrBudget | None) -> OCRFn:
    """The LLM engine, with its requests charged to ``budget`` if there is one."""
    if budget is None:
        return ocr_llm.ocr_image
    return functools.partial(ocr_llm.ocr_image, budget=budget)


def llm_row(
    page_idx: int, img: Image.Image, budget: OcrBudget | None = None
) -> dict[str, object]:
    """OCR one page with the LLM alone."""
    return _row(page_idx, llm_reader(budget)(img), "llm")


def dots_row(page_idx: int, img: Image.Image) -> dict[str, object]:
    """OCR one filter-blocked page with dots.mocr."""
    log.warning("ocr.llm_dots.fallback", page=page_idx)
    return _row(page_idx, ocr_dots.ocr_image(img), "dots")


def llm_dots_row(
    page_idx: int, img: Image.Image, budget: OcrBudget | None = None
) -> dict[str, object]:
    """OCR one page with the LLM, or with dots.mocr when the filter blocks it."""
    try:
        return llm_row(page_idx, img, budget)
    except ContentFilterError:
        return dots_row(page_idx, img)


def _numbered(
    rasterize: PageIter, pdf_path: Path, dpi: int
) -> Iterator[tuple[int, Image.Image]]:
    """Number the rendered pages from 1. Rendering starts on first use, so a
    document that cannot be opened is reported by ``write_rows``."""
    yield from enumerate(rasterize(pdf_path, dpi), start=1)


def _remove_stale_partials(pages_path: Path) -> None:
    """Delete the temp files a killed run of this card left beside ``pages_path``."""
    for stale in pages_path.parent.glob(f".{pages_path.name}.{'[0-9a-f]' * 32}.tmp"):
        stale.unlink(missing_ok=True)


def write_rows(
    pages_path: Path, rows: Iterable[dict[str, object]], engine: str
) -> tuple[int, str | None]:
    """Write ``rows`` to ``pages_path``; return ``(page_count, error_or_None)``.

    Rows go to a temp file beside it, which takes over the old file's mode and
    is moved into place once every row is written. An exception from ``rows``
    leaves ``pages_path`` as it was; ``page_count`` is then the number of pages
    done before it.
    """
    partial = pages_path.with_name(f".{pages_path.name}.{uuid.uuid4().hex}.tmp")
    page_count = 0
    dots_pages = 0
    try:
        _remove_stale_partials(pages_path)
        with partial.open("w") as fh:
            for row in rows:
                fh.write(json.dumps(row) + "\n")
                page_count += 1
                dots_pages += row["engine"] == "dots"
        if pages_path.exists():
            shutil.copymode(pages_path, partial)
        os.replace(partial, pages_path)
    except Exception as exc:
        return page_count, f"{type(exc).__name__}: {exc}"
    finally:
        partial.unlink(missing_ok=True)
    if engine == "llm-dots" and dots_pages:
        log.info("ocr.llm_dots.done", pages=page_count, dots_fallback=dots_pages)
    return page_count, None


def run_single_engine(
    pdf_path: Path,
    pages_path: Path,
    dpi: int,
    engine: str,
    run_ocr: OCRFn,
    rasterize: PageIter,
) -> tuple[int, str | None]:
    """Run one engine across every page; return ``(page_count, error_or_None)``."""
    return write_rows(
        pages_path,
        (
            _row(page_idx, run_ocr(img), engine)
            for page_idx, img in _numbered(rasterize, pdf_path, dpi)
        ),
        engine,
    )


def run_llm_dots_fallback(
    pdf_path: Path,
    pages_path: Path,
    dpi: int,
    rasterize: PageIter,
    budget: OcrBudget | None = None,
) -> tuple[int, str | None]:
    """LLM (Sonnet) per page; on Anthropic's content-filter 400, fall back to
    the local dots.mocr backstop for THAT page — no card abort.

    Per-page ``engine`` tag is ``llm`` normally, ``dots`` for a filter-blocked
    page, so a mixed doc (e.g. one sensitive page in an otherwise-clean card)
    keeps Sonnet everywhere except the blocked page. Other (non-filter) errors
    still propagate and fail the card, as before.
    """
    return write_rows(
        pages_path,
        (
            llm_dots_row(page_idx, img, budget)
            for page_idx, img in _numbered(rasterize, pdf_path, dpi)
        ),
        "llm-dots",
    )


def peak_rss_mb() -> float:
    """Peak resident set size of this process so far, in MB.

    Linux reports ``ru_maxrss`` in KiB (macOS reports bytes, but the OCR
    workers are only ever operated on Linux).
    """
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def done_all_summary(pdf_cards: int, engine: str, peak_rss_mb: float) -> dict[str, object]:
    """Build the kwargs for the final ``ocr.done_all`` summary log line."""
    return {
        "pdf_cards": pdf_cards,
        "engine": engine,
        "peak_rss_mb": round(peak_rss_mb, 1),
    }


def run_auto_engine(
    pdf_path: Path,
    pages_path: Path,
    dpi: int,
    primary_engine: str,
    run_primary: OCRFn,
    rasterize: PageIter,
    budget: OcrBudget | None = None,
) -> tuple[int, str | None]:
    """Run primary engine; LLM fallback on pages with confidence < threshold."""

    def one_page(page_idx: int, img: Image.Image) -> dict[str, object]:
        ptext, pconf = run_primary(img)
        llm_run: tuple[str, float] | None = None
        if ocr_auto.should_fallback(pconf):
            log.info(
                "ocr.auto.fallback",
                page=page_idx,
                primary_engine=primary_engine,
                primary_conf=pconf,
                threshold=settings.ocr_llm_threshold,
            )
            llm_run = llm_reader(budget)(img)
        return ocr_auto.build_auto_row(page_idx, primary_engine, ptext, pconf, llm_run)

    return write_rows(
        pages_path,
        (one_page(page_idx, img) for page_idx, img in _numbered(rasterize, pdf_path, dpi)),
        "auto",
    )
