"""Identical pages share one API call, and a cache file is whole or absent."""

from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from pursue_index.ocr import llm as ocr_llm

_USAGE = SimpleNamespace(
    input_tokens=10, output_tokens=5, cache_read_input_tokens=0, cache_creation_input_tokens=0
)


class _Api:
    """Fake client. Every answer differs, so a second call cannot go unnoticed."""

    def __init__(self) -> None:
        self.messages = self
        self.calls = 0
        self.live = self.peak = 0
        self.fail_first = False
        self._lock = threading.Lock()

    def create(self, **_request: Any) -> Any:
        with self._lock:
            self.calls += 1
            number = self.calls
            self.live += 1
            self.peak = max(self.peak, self.live)
        time.sleep(0.05)
        with self._lock:
            self.live -= 1
        if self.fail_first and number == 1:
            raise RuntimeError("connection lost")
        text = json.dumps({"text": f"answer {number}", "confidence": 90})
        return SimpleNamespace(content=[SimpleNamespace(text=text)], usage=_USAGE)


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Api:
    fake = _Api()
    monkeypatch.setattr(ocr_llm, "_cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(ocr_llm, "_get_anthropic_client", lambda: fake)
    return fake


def _page(shade: int = 0) -> Image.Image:
    return Image.new("RGB", (8, 8), (shade, shade, shade))


def _at_once(images: list[Image.Image]) -> list[Any]:
    """OCR every image at the same time; an exception is returned as a value."""
    gate = threading.Barrier(len(images))

    def one(img: Image.Image) -> Any:
        gate.wait(5)
        try:
            return ocr_llm.ocr_image_with_usage(img)
        except RuntimeError as exc:
            return exc

    with ThreadPoolExecutor(len(images)) as pool:
        return list(pool.map(one, images))


def test_identical_pages_in_flight_make_one_call(api: _Api) -> None:
    results = _at_once([_page(), _page()])
    assert api.calls == 1
    assert {(text, conf) for text, conf, _ in results} == {("answer 1", 90.0)}
    assert sorted(usage["input_tokens"] for *_, usage in results) == [0, 10], "counted once"


def test_different_pages_do_not_wait_for_each_other(api: _Api) -> None:
    _at_once([_page(shade) for shade in range(4)])
    assert api.calls == 4
    assert api.peak > 1


def test_a_failed_call_leaves_the_other_page_to_make_its_own(api: _Api) -> None:
    api.fail_first = True
    results = _at_once([_page(), _page()])
    assert api.calls == 2
    assert sum(isinstance(r, RuntimeError) for r in results) == 1


def test_an_interrupted_cache_write_leaves_nothing_to_read(
    api: _Api, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def interrupted(*_args: Any) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupted)
        with pytest.raises(KeyboardInterrupt):
            ocr_llm.ocr_image(_page())
    assert list((tmp_path / "cache").iterdir()) == []

    assert ocr_llm.ocr_image(_page()) == ("answer 2", 90.0)
    assert ocr_llm.ocr_image(_page()) == ("answer 2", 90.0)
    assert [p.suffix for p in (tmp_path / "cache").iterdir()] == [".json"]
