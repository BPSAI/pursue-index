"""An interrupted OCR run starts no more pages, and keeps the ones in flight."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from PIL import Image

from pursue_index.config import settings
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.page_pool import PagePool
from pursue_index.scrape.types import CardMetadata, Manifest


class _Work:
    """Page work that holds every page until ``release`` is set."""

    def __init__(self, expected: int) -> None:
        self.started: list[int] = []
        self.all_started = threading.Event()
        self.release = threading.Event()
        self._expected = expected
        self._lock = threading.Lock()

    def __call__(self, n: int) -> int:
        with self._lock:
            self.started.append(n)
            if len(self.started) == self._expected:
                self.all_started.set()
        assert self.release.wait(5)
        return n


def test_no_page_is_submitted_after_a_stop_and_those_in_flight_are_returned() -> None:
    work = _Work(expected=3)
    got: list[int] = []

    def card(pool: PagePool) -> None:
        for result in pool.map_ordered(work, range(50)):
            got.append(result)

    with PagePool(3) as pool, ThreadPoolExecutor(1) as cards:
        running = cards.submit(card, pool)
        try:
            assert work.all_started.wait(5)
            pool.stop()
        finally:
            work.release.set()
        with pytest.raises(RuntimeError, match="stopped"):
            running.result(5)
    assert sorted(work.started) == [0, 1, 2]
    assert got == [0, 1, 2]


def test_a_stopped_pool_takes_no_new_caller() -> None:
    started: list[int] = []
    with PagePool(2) as pool:
        pool.stop()
        with pytest.raises(RuntimeError, match="stopped"):
            list(pool.map_ordered(started.append, range(3)))
    assert started == []


@pytest.mark.parametrize("interrupt", [KeyboardInterrupt, asyncio.CancelledError])
def test_an_interrupt_in_the_with_block_stops_the_pool(
    interrupt: type[BaseException],
) -> None:
    """Another card is mid-run when the block is interrupted."""
    work = _Work(expected=2)
    with ThreadPoolExecutor(2) as cards:
        pool = PagePool(2)
        running = cards.submit(lambda: list(pool.map_ordered(work, range(50))))

        def interrupted() -> None:
            with pool:
                assert work.all_started.wait(5)
                raise interrupt

        block = cards.submit(interrupted)
        time.sleep(0.1)
        work.release.set()
        with pytest.raises(interrupt):
            block.result(5)
        with pytest.raises(RuntimeError, match="stopped"):
            running.result(5)
    assert sorted(work.started) == [0, 1]


def test_cancelling_an_ocr_run_stops_submitting_pages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ctrl-C reaches ``ocr_all`` as a cancellation. Two cards are open and a
    third is waiting its turn."""
    work = _Work(expected=4)
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setattr(ocr_pipeline, "asset_path_for", lambda c: tmp_path / f"{c.card_id}.pdf")
    monkeypatch.setattr(ocr_pooled, "page_count", lambda _path: 30)
    monkeypatch.setattr(
        ocr_pooled, "render_page", lambda _path, page, _dpi: Image.new("RGB", (page, 1))
    )
    monkeypatch.setattr(ocr_llm, "ocr_image", lambda img: (f"text {work(img.width)}", 90.0))
    cards = []
    for card_id in "abc":
        (tmp_path / f"{card_id}.pdf").write_bytes(b"%PDF")
        cards.append(CardMetadata(
            card_id=card_id, title="t", asset_type="PDF", agency="FBI",
            asset_url=f"https://www.war.gov/medialink/ufo/{card_id}.pdf",
        ))
    manifest = Manifest(
        source_url="https://example.com/x.csv", fetched_at="2026-05-22T00:00:00Z",
        csv_sha256="0" * 64, cards=cards,
    )

    async def interrupted_run() -> None:
        run = asyncio.create_task(
            ocr_pipeline.ocr_all(manifest, engine="llm", concurrency=2, page_concurrency=4)
        )
        try:
            assert await asyncio.to_thread(work.all_started.wait, 5)
            run.cancel()
            with pytest.raises(asyncio.CancelledError):
                await run
        finally:
            work.release.set()

    asyncio.run(interrupted_run())  # returns once the card threads have ended

    assert len(work.started) == 4
    assert not (settings.ocr_dir / "c").exists()
    written = 0
    for card_id in "ab":
        meta = json.loads((settings.ocr_dir / card_id / "meta.json").read_text())
        assert meta["status"] == "failed", "so the next run takes the card up again"
        assert "stopped" in meta["error"]
        rows = (settings.ocr_dir / card_id / "pages.jsonl").read_text().splitlines()
        assert [json.loads(r)["page"] for r in rows] == list(range(1, len(rows) + 1))
        written += len(rows)
    assert written == 4, "every page in flight is written"
