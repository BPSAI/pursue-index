"""Page-level OCR: one card's pages spread over the run's shared page pool.

Only the engines that wait on the API use this path. The local engines are
bound by one GPU or the CPU, so running their pages side by side gains nothing.
"""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import Future
from pathlib import Path

from pdf2image import convert_from_path, pdfinfo_from_path
from PIL import Image

from pursue_index.config import settings
from pursue_index.ocr import runners
from pursue_index.ocr.budget import OcrBudget
from pursue_index.ocr.llm import ContentFilterError
from pursue_index.page_pool import PagePool

POOLED_ENGINES = ("llm", "llm-dots")

Row = dict[str, object]


def pool_for(engine: str, page_concurrency: int | None) -> PagePool | None:
    """A run's shared page pool; ``None`` for engines that do not use one."""
    if engine not in POOLED_ENGINES:
        return None
    return PagePool(
        page_concurrency if page_concurrency is not None else settings.page_concurrency
    )


def page_count(path: Path) -> int:
    return int(pdfinfo_from_path(str(path))["Pages"])


def render_page(path: Path, page: int, dpi: int) -> Image.Image:
    """Render one 1-based page; the pixels match ``pipeline.rasterize_pdf``."""
    return convert_from_path(str(path), dpi=dpi, first_page=page, last_page=page)[0]


def run_pooled(
    pdf_path: Path, pages_path: Path, dpi: int, engine: str, pool: PagePool,
    budget: OcrBudget | None = None,
) -> tuple[int, str | None]:
    """OCR every page through ``pool``; return ``(page_count, error_or_None)``.

    A page is rendered inside its slot and released when its row is built, so
    the pool's limit also bounds how many rendered pages exist at once.

    With ``llm-dots``, a page the filter blocks leaves its slot and queues for
    the one local dots.mocr worker. It is rendered again when its turn comes,
    so the queue holds no images; at most one page exists beyond the limit.
    """

    def on_dots(page: int) -> Row:
        return runners.dots_row(page, render_page(pdf_path, page, dpi))

    def one_page(page: int) -> Row | Future[Row]:
        try:
            return runners.llm_row(page, render_page(pdf_path, page, dpi), budget)
        except ContentFilterError:
            if engine != "llm-dots":
                raise
            return pool.hand_off(lambda: on_dots(page))

    def rows() -> Iterator[Row]:
        yield from pool.map_ordered(one_page, range(1, page_count(pdf_path) + 1))

    return runners.write_rows(pages_path, rows(), engine)
