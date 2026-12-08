"""Page-level OCR: one card's pages spread over the run's shared page pool.

Only the engines that wait on the API use this path. The local engines are
bound by one GPU or the CPU, so running their pages side by side gains nothing.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from pdf2image import convert_from_path, pdfinfo_from_path
from PIL import Image

from pursue_index.ocr import runners
from pursue_index.page_pool import PagePool

POOLED_ENGINES = ("llm", "llm-dots")


def page_count(path: Path) -> int:
    return int(pdfinfo_from_path(str(path))["Pages"])


def render_page(path: Path, page: int, dpi: int) -> Image.Image:
    """Render one 1-based page; the pixels match ``pipeline.rasterize_pdf``."""
    return convert_from_path(str(path), dpi=dpi, first_page=page, last_page=page)[0]


def run_pooled(
    pdf_path: Path, pages_path: Path, dpi: int, engine: str, pool: PagePool
) -> tuple[int, str | None]:
    """OCR every page through ``pool``; return ``(page_count, error_or_None)``.

    A page is rendered inside its slot and released when its row is built, so
    the pool's limit also bounds how many rendered pages exist at once.
    """
    build_row = runners.llm_dots_row if engine == "llm-dots" else runners.llm_row

    def one_page(page: int) -> dict[str, object]:
        return build_row(page, render_page(pdf_path, page, dpi))

    def rows() -> Iterator[dict[str, object]]:
        yield from pool.map_ordered(one_page, range(1, page_count(pdf_path) + 1))

    return runners.write_rows(pages_path, rows(), engine)
