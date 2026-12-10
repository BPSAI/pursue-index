"""The OCR benchmark reserves a page's worst case including its truncation retry.

``ocr_llm.ocr_image`` asks for a page at ``OCR_FIRST_MAX_TOKENS`` and, when the
reply is cut off there, once more at ``OCR_RETRY_MAX_TOKENS``. ``run_llm`` must
reserve both requests' worst case before the page is sent, so a retried page
cannot take the run past its cap before the cap binds.

The Anthropic SDK is faked; nothing here makes a network call.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _ocr_benchmark_candidates as obcands  # noqa: E402
import _ocr_benchmark_llm as obl  # noqa: E402

from pursue_index.ocr import llm as ocr_llm  # noqa: E402
from pursue_index.release import rates  # noqa: E402

FIXTURE_PDF = Path(__file__).resolve().parents[1] / "fixtures" / "ocr_three_page.pdf"


class _Usage:
    def __init__(self, input_tokens: int, output_tokens: int) -> None:
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.cache_read_input_tokens = 0
        self.cache_creation_input_tokens = 0


class _Block:
    def __init__(self, text: str) -> None:
        self.text = text


class _Message:
    def __init__(self, stop_reason: str, usage: _Usage) -> None:
        self.content = [_Block('{"text": "page text", "confidence": 90}')]
        self.stop_reason = stop_reason
        self.usage = usage


class _TruncatesOnce:
    """Cuts the first reply off at its limit; answers the retry in full."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> _Message:
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            return _Message("max_tokens", _Usage(1200, kwargs["max_tokens"]))
        return _Message("end_turn", _Usage(1200, 5000))


class _Client:
    def __init__(self) -> None:
        self.messages = _TruncatesOnce()


def _images(n: int) -> list:
    from pdf2image import convert_from_path

    return convert_from_path(str(FIXTURE_PDF), dpi=72)[:n]


def _request_worst(candidate: obcands.Candidate, out_tokens: int) -> float:
    # Input billed at the cache-write rate, output at its ceiling.
    return (rates.WORST_CASE_IMAGE_INPUT_TOKENS / 1e6 * candidate.price_input_per_m
            * rates.CACHE_WRITE_MULTIPLE
            + out_tokens / 1e6 * candidate.price_output_per_m)


def _fake_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Client:
    client = _Client()
    monkeypatch.setattr(ocr_llm, "_get_anthropic_client", lambda: client)
    monkeypatch.setattr(ocr_llm, "_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(obl, "LLM_CALL_DELAY_S", 0)
    return client


def test_a_pages_reserve_is_its_first_request_plus_its_retry_at_worst() -> None:
    truth = obcands.DEFAULT_CANDIDATE
    expected = (_request_worst(truth, rates.OCR_FIRST_MAX_TOKENS)
                + _request_worst(truth, rates.OCR_RETRY_MAX_TOKENS))
    assert obl.page_reserve_usd(truth) == pytest.approx(expected)


def test_a_cap_that_fits_the_first_request_but_not_its_retry_refuses_the_page(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _fake_client(monkeypatch, tmp_path)
    truth = obcands.DEFAULT_CANDIDATE
    first = _request_worst(truth, rates.OCR_FIRST_MAX_TOKENS)
    budget = obcands.Budget(cap_usd=first * 1.5)
    with pytest.raises(obcands.CapReachedError):
        obl.run_llm(_images(1), truth, budget)
    assert client.messages.calls == []  # refused before any request was sent
    assert budget.spent_usd == 0


def test_a_cap_that_fits_first_plus_retry_sends_the_page_and_charges_both(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _fake_client(monkeypatch, tmp_path)
    truth = obcands.DEFAULT_CANDIDATE
    budget = obcands.Budget(cap_usd=obl.page_reserve_usd(truth))
    rows = obl.run_llm(_images(1), truth, budget)
    assert [c["max_tokens"] for c in client.messages.calls] == [
        rates.OCR_FIRST_MAX_TOKENS, rates.OCR_RETRY_MAX_TOKENS]
    both = (2 * 1200 / 1e6 * truth.price_input_per_m
            + (rates.OCR_FIRST_MAX_TOKENS + 5000) / 1e6 * truth.price_output_per_m)
    assert rows[0]["cost_usd"] == pytest.approx(both)
    assert budget.spent_usd == pytest.approx(both)
