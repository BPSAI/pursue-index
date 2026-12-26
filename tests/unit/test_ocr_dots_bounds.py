"""The dots backstop is bounded in time and in how much of the pool it can hold.

The worker is a small local script that speaks the real worker's protocol.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from PIL import Image

from pursue_index.ocr import dots as ocr_dots
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.ocr.llm import ContentFilterError
from pursue_index.page_pool import PagePool

# Hangs once, on request number ``hang_at``; a later process finds the marker
# file and answers. ``load`` is how long it takes before reading requests.
_WORKER = """
import json, pathlib, sys, time
marker = pathlib.Path({marker!r})
time.sleep({load})
for number, line in enumerate(sys.stdin, start=1):
    if number == {hang_at} and not marker.exists():
        marker.touch()
        time.sleep(4)
    print(json.dumps({{"text": "answer", "confidence": 88}}), flush=True)
"""


@pytest.fixture(autouse=True)
def _no_worker_left() -> Iterator[None]:
    ocr_dots.shutdown()
    yield
    ocr_dots.shutdown()


def _install(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, hang_at: int, load: float = 0.0
) -> None:
    script = tmp_path / "worker.py"
    script.write_text(_WORKER.format(marker=str(tmp_path / "hung"), hang_at=hang_at, load=load))
    monkeypatch.setenv("PURSUE_DOTS_PYTHON", sys.executable)
    monkeypatch.setenv("PURSUE_DOTS_WORKER", str(script))
    monkeypatch.setenv("PURSUE_DOTS_MODEL", "/unused/in/fake")


def _limits(monkeypatch: pytest.MonkeyPatch, *, load: float, page: float) -> None:
    monkeypatch.setattr(ocr_dots, "LOAD_TIMEOUT_S", load, raising=False)
    monkeypatch.setattr(ocr_dots, "PAGE_TIMEOUT_S", page, raising=False)


def test_a_hung_worker_times_out_and_the_next_page_gets_a_new_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(monkeypatch, tmp_path, hang_at=1)
    _limits(monkeypatch, load=0.5, page=0.5)
    start = time.monotonic()
    with pytest.raises(RuntimeError, match="dots worker gave no answer within 1 s"):
        ocr_dots.ocr_image(Image.new("RGB", (8, 8)))
    assert time.monotonic() - start < 3
    (tmp_path / "hung").touch()  # in case the worker was stopped before it read
    _limits(monkeypatch, load=20, page=20)
    assert ocr_dots.ocr_image(Image.new("RGB", (8, 8))) == ("answer", 88.0)


def test_only_the_first_page_is_allowed_the_model_load(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(monkeypatch, tmp_path, hang_at=2, load=0.8)
    _limits(monkeypatch, load=20, page=0.5)
    assert ocr_dots.ocr_image(Image.new("RGB", (8, 8))) == ("answer", 88.0)
    with pytest.raises(RuntimeError, match=r"within 0\.5 s"):
        ocr_dots.ocr_image(Image.new("RGB", (8, 8)))


# The first process ends its output after ``before`` and stays alive; a later
# process finds the marker file and answers.
_SILENT_WORKER = """
import json, os, pathlib, sys, time
marker = pathlib.Path({marker!r})
first = not marker.exists()
marker.touch()
for line in sys.stdin:
    if first:
        os.write(1, {before!r})
        os.close(1)
        time.sleep(30)
        os._exit(0)
    print(json.dumps({{"text": "answer", "confidence": 88}}), flush=True)
"""


@pytest.mark.parametrize("before", [b"", b"\xff\n"], ids=["closed", "undecodable"])
def test_a_worker_whose_output_ends_is_replaced_for_the_next_page(
    before: bytes, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(monkeypatch, tmp_path, hang_at=0)
    (tmp_path / "worker.py").write_text(
        _SILENT_WORKER.format(marker=str(tmp_path / "ran"), before=before)
    )
    _limits(monkeypatch, load=0, page=20)
    page = Image.new("RGB", (8, 8))
    with pytest.raises(RuntimeError, match="closed stdout without a response"):
        ocr_dots.ocr_image(page)
    first = ocr_dots._worker
    assert first is not None
    assert ocr_dots.ocr_image(page) == ("answer", 88.0)
    assert first.proc.poll() is not None, "the silent worker no longer holds the GPU"


def test_output_that_ends_between_pages_costs_no_page(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install(monkeypatch, tmp_path, hang_at=0)
    (tmp_path / "worker.py").write_text(_SILENT_WORKER.format(
        marker=str(tmp_path / "ran"), before=b'{"text": "first", "confidence": 88}\n'
    ))
    _limits(monkeypatch, load=0, page=20)
    page = Image.new("RGB", (8, 8))
    assert ocr_dots.ocr_image(page) == ("first", 88.0)
    first = ocr_dots._worker
    assert first is not None
    deadline = time.monotonic() + 2
    while not first.abandoned and time.monotonic() < deadline:
        time.sleep(0.01)
    assert ocr_dots.ocr_image(page) == ("answer", 88.0)
    assert first.proc.poll() is not None, "the silent worker no longer holds the GPU"


class _Document:
    """Fake renderer and engines. Pages 1 to ``blocked`` trip the filter, and
    dots answers only once every other page is done."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, pages: int, blocked: int) -> None:
        self.blocked = blocked
        self.others_left = pages - blocked
        self.others_done = threading.Event()
        self.on_dots = self.peak_on_dots = 0
        self.dots_ok: list[bool] = []
        self._lock = threading.Lock()
        monkeypatch.setattr(ocr_pooled, "page_count", lambda _path: pages)
        monkeypatch.setattr(
            ocr_pooled, "render_page", lambda _path, page, _dpi: Image.new("RGB", (page, 1))
        )
        monkeypatch.setattr(ocr_llm, "ocr_image", self.llm)
        monkeypatch.setattr(ocr_dots, "ocr_image", self.dots)

    def llm(self, img: Image.Image) -> tuple[str, float]:
        if img.width <= self.blocked:
            raise ContentFilterError("blocked")
        with self._lock:
            self.others_left -= 1
            if self.others_left == 0:
                self.others_done.set()
        return f"llm {img.width}", 90.0

    def dots(self, img: Image.Image) -> tuple[str, float]:
        with self._lock:
            self.on_dots += 1
            self.peak_on_dots = max(self.peak_on_dots, self.on_dots)
        self.dots_ok.append(self.others_done.wait(2))
        with self._lock:
            self.on_dots -= 1
        return f"dots {img.width}", 70.0


def _run(tmp_path: Path, pool: PagePool) -> tuple[tuple[int, str | None], list[dict[str, object]]]:
    out = tmp_path / "pages.jsonl"
    result = ocr_pooled.run_pooled(tmp_path / "x.pdf", out, 300, "llm-dots", pool)
    text = out.read_text() if out.exists() else ""
    return result, [json.loads(line) for line in text.splitlines()]


def test_blocked_pages_wait_for_dots_without_holding_up_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """More blocked pages than slots: the rest of the card still gets through."""
    document = _Document(monkeypatch, pages=20, blocked=6)
    with PagePool(3) as pool:
        result, rows = _run(tmp_path, pool)
    assert document.dots_ok == [True] * 6, "the other pages finished while dots was busy"
    assert document.peak_on_dots == 1
    assert result == (20, None)
    assert [r["page"] for r in rows] == list(range(1, 21))
    assert [r["text"] for r in rows[:7]] == [f"dots {n}" for n in range(1, 7)] + ["llm 7"]
    assert [r["engine"] for r in rows] == ["dots"] * 6 + ["llm"] * 14


def test_a_dots_failure_ends_the_card_at_that_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _Document(monkeypatch, pages=4, blocked=0)
    real_llm = ocr_llm.ocr_image

    def llm(img: Image.Image) -> tuple[str, float]:
        if img.width == 3:
            raise ContentFilterError("blocked")
        return real_llm(img)

    def dots(_img: Image.Image) -> tuple[str, float]:
        raise RuntimeError("dots worker gave no answer")

    monkeypatch.setattr(ocr_llm, "ocr_image", llm)
    monkeypatch.setattr(ocr_dots, "ocr_image", dots)
    with PagePool(2) as pool:
        (count, error), rows = _run(tmp_path, pool)
    assert count == 2
    assert rows == [], "a failed card writes no rows"
    assert error == "RuntimeError: dots worker gave no answer"


def test_a_stop_drops_the_pages_still_queued_for_dots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page on dots finishes and is counted; the queue behind it is not run."""
    document = _Document(monkeypatch, pages=6, blocked=6)
    reached_dots = threading.Event()
    seen: list[int] = []

    def dots(img: Image.Image) -> tuple[str, float]:
        seen.append(img.width)
        reached_dots.set()
        return document.dots(img)

    monkeypatch.setattr(ocr_dots, "ocr_image", dots)
    with PagePool(6) as pool, ThreadPoolExecutor(1) as cards:
        running = cards.submit(_run, tmp_path, pool)
        assert reached_dots.wait(5)
        pool.stop()
        document.others_done.set()
        (count, error), rows = running.result(5)
    assert len(seen) == 1
    assert count == seen.count(1), "only counted if no earlier page is missing"
    assert rows == []
    assert error is not None
    assert "stopped" in error
