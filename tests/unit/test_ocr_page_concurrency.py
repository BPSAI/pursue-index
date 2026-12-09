"""``pursue ocr run`` shares one page limit across cards.

The per-card files must not be able to tell: ``pages.jsonl`` and ``meta.json``
are compared with what the serial path writes for the same pages.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from pursue_index.config import settings
from pursue_index.config.settings import Settings
from pursue_index.ocr import dots as ocr_dots
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.ocr.batch import OcrBatchError
from pursue_index.ocr.llm import ContentFilterError
from pursue_index.scrape.types import CardMetadata, Manifest

BLOCKED_PAGE = 2


class _Pages:
    """Fake renderer + engine. A page's number travels as its image width."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, counts: dict[str, int]) -> None:
        self.counts = counts
        self.fail_at: int | None = None
        self.blocked: int | None = BLOCKED_PAGE
        self.delay = 0.0
        self.lock = threading.Lock()
        self.live = 0
        self.peak = 0
        self.order: list[str] = []
        monkeypatch.setattr(ocr_pooled, "page_count", lambda path: counts[path.stem])
        monkeypatch.setattr(ocr_pooled, "render_page", self.render)
        monkeypatch.setattr(ocr_pipeline, "rasterize_pdf", self.rasterize)
        monkeypatch.setattr(ocr_llm, "ocr_image", self.llm)
        monkeypatch.setattr(ocr_dots, "ocr_image", lambda img: (f"dots {img.width}", 70.0))

    def render(self, path: Path, page: int, _dpi: int) -> Image.Image:
        with self.lock:
            self.live += 1
            self.peak = max(self.peak, self.live)
            self.order.append(path.stem)
        return Image.new("RGB", (page, 1))

    def rasterize(self, path: Path, dpi: int) -> Iterator[Image.Image]:
        for page in range(1, self.counts[path.stem] + 1):
            yield self.render(path, page, dpi)

    def llm(self, img: Image.Image) -> tuple[str, float]:
        time.sleep(self.delay * (2 if img.width % 3 == 1 else 1))
        with self.lock:
            self.live -= 1
        if img.width == self.fail_at:
            raise RuntimeError(f"page {img.width} broke")
        if img.width == self.blocked:
            raise ContentFilterError("blocked")
        return f"text {img.width}", 90.0


def _manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ids: list[str]) -> Manifest:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(
        ocr_pipeline, "asset_path_for", lambda card: tmp_path / f"{card.card_id}.pdf"
    )
    for card_id in ids:
        (tmp_path / f"{card_id}.pdf").write_bytes(f"%PDF {card_id}".encode())
    cards = [
        CardMetadata(
            card_id=card_id, title="t", asset_type="PDF", agency="FBI",
            asset_url=f"https://www.war.gov/medialink/ufo/{card_id}.pdf",
            asset_filename=f"{card_id}.pdf",
        )
        for card_id in ids
    ]
    return Manifest(
        source_url="https://example.com/x.csv", fetched_at="2026-05-22T00:00:00Z",
        csv_sha256="0" * 64, cards=cards,
    )


def _serial_and_pooled(
    manifest: Manifest, tmp_path: Path, engine: str
) -> list[tuple[str | None, dict[str, object]]]:
    """Run the one card both ways; return each run's pages text (``None`` if it
    wrote no file) and stable meta."""
    card = manifest.cards[0]
    serial_dir = tmp_path / "serial"
    ocr_pipeline.ocr_card(card, tmp_path / f"{card.card_id}.pdf", serial_dir, engine=engine)
    with contextlib.suppress(OcrBatchError):
        asyncio.run(ocr_pipeline.ocr_all(manifest, engine=engine, page_concurrency=4))
    out = []
    for directory in (serial_dir, settings.ocr_dir / card.card_id):
        meta = json.loads((directory / "meta.json").read_text())
        assert meta.pop("started_at") <= meta.pop("finished_at")
        assert meta.pop("duration_s") >= 0
        pages = directory / "pages.jsonl"
        out.append((pages.read_text() if pages.exists() else None, meta))
    return out


def test_pooled_output_matches_the_serial_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pages = _Pages(monkeypatch, {"a": 9})
    pages.delay = 0.003
    serial, pooled = _serial_and_pooled(
        _manifest(tmp_path, monkeypatch, ["a"]), tmp_path, "llm-dots"
    )
    assert pooled == serial
    assert pooled[0] is not None
    rows = [json.loads(line) for line in pooled[0].splitlines()]
    assert [r["page"] for r in rows] == list(range(1, 10))
    assert [r["page"] for r in rows if r["engine"] == "dots"] == [BLOCKED_PAGE]
    assert pooled[1]["status"] == "ok"
    assert pooled[1]["page_count"] == 9


@pytest.mark.parametrize("engine", ["llm", "llm-dots"])
def test_a_failed_page_leaves_the_same_files_as_a_serial_run(
    engine: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``llm`` fails at the blocked page (no backstop); ``llm-dots`` at page 5."""
    _Pages(monkeypatch, {"a": 9}).fail_at = 5
    serial, pooled = _serial_and_pooled(
        _manifest(tmp_path, monkeypatch, ["a"]), tmp_path, engine
    )
    assert pooled == serial
    assert pooled[0] is None
    assert pooled[1]["status"] == "failed"
    assert pooled[1]["page_count"] == (4 if engine == "llm-dots" else 1)


def test_rendered_pages_stay_within_the_limit_and_cards_interleave(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pages = _Pages(monkeypatch, {"a": 40, "b": 6, "c": 6})
    pages.delay = 0.003
    pages.blocked = None
    manifest =_manifest(tmp_path, monkeypatch, ["a", "b", "c"])
    asyncio.run(
        ocr_pipeline.ocr_all(manifest, engine="llm-dots", concurrency=3, page_concurrency=4)
    )
    assert pages.peak == 4, "one long card fills every slot, and never more"
    last = {card: len(pages.order) - pages.order[::-1].index(card) for card in "abc"}
    assert max(last["b"], last["c"]) < last["a"]


def test_the_default_limit_comes_from_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pages = _Pages(monkeypatch, {"a": 20})
    pages.delay = 0.003
    pages.blocked = None
    monkeypatch.setattr(settings, "page_concurrency", 3)
    asyncio.run(
        ocr_pipeline.ocr_all(_manifest(tmp_path, monkeypatch, ["a"]), engine="llm-dots")
    )
    assert pages.peak == 3


def test_the_environment_sets_the_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PURSUE_PAGE_CONCURRENCY", "5")
    assert Settings(_env_file=None).page_concurrency == 5
    monkeypatch.setenv("PURSUE_PAGE_CONCURRENCY", "0")
    with pytest.raises(ValueError, match=r"(?i)page_concurrency"):
        Settings(_env_file=None)


def test_the_command_line_passes_the_limit_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pursue_index.cli.commands import app

    path = tmp_path / "manifest.json"
    path.write_text(_manifest(tmp_path, monkeypatch, []).model_dump_json(by_alias=True))
    seen: dict[str, object] = {}

    async def fake_ocr_all(_manifest: Manifest, **kwargs: object) -> None:
        seen.update(kwargs)

    monkeypatch.setattr(ocr_pipeline, "ocr_all", fake_ocr_all)
    args = ["ocr", "run", "--manifest", str(path), "--budget-usd", "5", "--page-concurrency"]
    assert CliRunner().invoke(app, [*args, "6"]).exit_code == 0
    assert seen["page_concurrency"] == 6
    assert CliRunner().invoke(app, [*args, "0"]).exit_code == 2


def test_pooled_rendering_matches_the_streaming_rasterizer() -> None:
    """Same pixels, so the image-keyed result cache still hits."""
    pdf = Path(__file__).parent.parent / "fixtures" / "ocr_three_page.pdf"
    streamed = list(ocr_pipeline.rasterize_pdf(pdf, dpi=72))
    assert ocr_pooled.page_count(pdf) == len(streamed) == 3
    for number, img in enumerate(streamed, start=1):
        assert ocr_pooled.render_page(pdf, number, 72).tobytes() == img.tobytes()
