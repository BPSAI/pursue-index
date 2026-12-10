"""A page is first asked for at 4,096 output tokens, and asked once more at
8,192 only if that reply was cut off at its limit.

The first attempt is reserved at its own worst case. The retry is reserved at
its larger one only when it is sent, against what is left of the cap.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from pursue_index.config import settings
from pursue_index.ocr import budget as ocr_budget
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import llm_cache
from pursue_index.ocr.budget import MAX_CALL_USD, BudgetReachedError, OcrBudget, budget_for
from pursue_index.release import rates
from pursue_index.release.rates import OCR_MIN_CAP_USD, RATES_TABLE
from tests.support.ocr_sdk import Sdk, install_sdk, usage

_IN_WORST = 1_600 + 1_000 + 20  # image + system prompt + slack, as in rates.py


@pytest.fixture
def sdk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Sdk:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    return install_sdk(monkeypatch)


def _reply(text: str, stop_reason: str, used: object | None = None) -> SimpleNamespace:
    body = json.dumps({"text": text, "confidence": 90})
    return SimpleNamespace(
        content=[SimpleNamespace(text=body)],
        usage=used if used is not None else usage(),
        stop_reason=stop_reason,
    )


def _budget(cap: float) -> OcrBudget:
    budget = budget_for("llm", cap)
    assert budget is not None
    return budget


def _page() -> Image.Image:
    return Image.new("RGB", (3, 1))


def _limits(sdk: Sdk) -> list[int]:
    return [request["max_tokens"] for request in sdk.requests]


def test_the_limits_are_4096_then_8192() -> None:
    assert (rates.OCR_FIRST_MAX_TOKENS, rates.OCR_RETRY_MAX_TOKENS) == (4_096, 8_192)


def test_the_first_request_asks_for_4096_tokens(sdk: Sdk) -> None:
    sdk.script = [_reply("whole page", "end_turn")]
    ocr_llm.ocr_image(_page())
    assert _limits(sdk) == [4_096]


def test_a_reply_that_ended_on_its_own_is_not_retried(sdk: Sdk) -> None:
    sdk.script = [_reply("whole page", "end_turn")]
    text, _ = ocr_llm.ocr_image(_page(), _budget(10.0))
    assert text == "whole page"
    assert sdk.sent == 1


def test_a_truncated_reply_is_asked_for_once_more_at_8192(sdk: Sdk) -> None:
    sdk.script = [_reply("cut off", "max_tokens"), _reply("whole page", "end_turn")]
    text, _ = ocr_llm.ocr_image(_page(), _budget(10.0))
    assert _limits(sdk) == [4_096, 8_192]
    assert text == "whole page"
    assert llm_cache.load(ocr_llm._cache_dir(), ocr_llm._cache_key(_page()))[0] == "whole page"
    assert ocr_llm.ocr_image(_page())[0] == "whole page"
    assert sdk.sent == 2, "the retry's reply is what was cached"


def test_a_second_truncation_is_not_retried_again(sdk: Sdk) -> None:
    sdk.script = [_reply("cut off", "max_tokens"), _reply("cut off later", "max_tokens")]
    text, _ = ocr_llm.ocr_image(_page(), _budget(10.0))
    assert _limits(sdk) == [4_096, 8_192]
    assert text == "cut off later"


def test_the_usage_returned_covers_both_requests(sdk: Sdk) -> None:
    sdk.script = [_reply("cut off", "max_tokens"), _reply("whole page", "end_turn")]
    _, _, used = ocr_llm.ocr_image_with_usage(_page())
    assert used["input_tokens"] == 2_000
    assert used["output_tokens"] == 2_000


def test_the_ocr_worst_case_is_priced_at_the_first_attempts_limit() -> None:
    first = (_IN_WORST * 3.75 + 4_096 * 15.00) / 1e6
    retry = (_IN_WORST * 3.75 + 8_192 * 15.00) / 1e6
    reserved = MAX_CALL_USD
    assert pytest.approx(first) == RATES_TABLE["ocr"].high
    assert reserved == RATES_TABLE["ocr"].high
    assert pytest.approx(retry) == ocr_budget.RETRY_CALL_USD


def test_the_retry_never_costs_more_than_its_reservation() -> None:
    request = ocr_llm._build_request("", rates.OCR_RETRY_MAX_TOKENS)
    prompt_tokens = len(str(request["system"]) + str(request["messages"])) / 3
    worst = (1_600 + prompt_tokens) * 3.75 + request["max_tokens"] * 15.00
    assert worst / 1e6 <= ocr_budget.RETRY_CALL_USD


def test_a_retry_the_cap_cannot_cover_is_not_sent(sdk: Sdk) -> None:
    """At the minimum cap a page alone always has room for its retry; here an
    earlier page has spent part of it."""
    first = usage(input_tokens=1_000, output_tokens=4_096)
    first_usd = (1_000 * 3.00 + 4_096 * 15.00) / 1e6
    budget = _budget(OCR_MIN_CAP_USD)
    budget.charge(lambda: SimpleNamespace(usage=first))
    assert 2 * first_usd + ocr_budget.RETRY_CALL_USD > OCR_MIN_CAP_USD
    sdk.script = [_reply("cut off", "max_tokens", first), _reply("whole page", "end_turn")]
    with pytest.raises(BudgetReachedError):
        ocr_llm.ocr_image(_page(), budget)
    assert sdk.sent == 1
    assert budget.spent_usd == pytest.approx(2 * first_usd)
    with pytest.raises(llm_cache.CacheMissError):
        ocr_llm.ocr_image_with_usage(_page(), cache_only=True)


def test_a_retry_with_room_is_charged_at_its_usage(sdk: Sdk) -> None:
    sdk.script = [_reply("cut off", "max_tokens"), _reply("whole page", "end_turn")]
    budget = _budget(10.0)
    ocr_llm.ocr_image(_page(), budget)
    assert budget.spent_usd == pytest.approx(2 * (1_000 * 3.00 + 1_000 * 15.00) / 1e6)


def test_a_retry_without_usage_is_counted_at_its_own_worst_case() -> None:
    budget = _budget(10.0)
    reply = SimpleNamespace(content=[], usage=None)
    budget.charge(lambda: reply, worst_usd=ocr_budget.RETRY_CALL_USD)
    assert budget.spent_usd == pytest.approx(ocr_budget.RETRY_CALL_USD)


def test_a_request_in_flight_holds_the_amount_it_reserved() -> None:
    """A retry and two first attempts in flight hold 0.1327 + 2 x 0.0713 of a
    0.25 cap, so a fourth request waits; counted at one fixed 0.0713 each it
    would go."""
    cap = 0.25
    assert OCR_MIN_CAP_USD <= 3 * MAX_CALL_USD <= cap < ocr_budget.RETRY_CALL_USD + 2 * MAX_CALL_USD
    budget = _budget(cap)
    release = threading.Event()
    started = [threading.Event(), threading.Event(), threading.Event()]
    fourth_sent = threading.Event()

    def held(started_now: threading.Event) -> Any:
        started_now.set()
        assert release.wait(5)
        return SimpleNamespace(usage=usage(input_tokens=1, output_tokens=0))

    def fourth() -> Any:
        fourth_sent.set()
        return SimpleNamespace(usage=usage(input_tokens=1, output_tokens=0))

    with ThreadPoolExecutor(4) as pool:
        retry = pool.submit(budget.charge, lambda: held(started[0]), worst_usd=ocr_budget.RETRY_CALL_USD)
        assert started[0].wait(5)
        firsts = [
            pool.submit(budget.charge, lambda event=event: held(event)) for event in started[1:]
        ]
        assert all(event.wait(5) for event in started[1:])
        waiting = pool.submit(budget.charge, fourth)
        try:
            assert not fourth_sent.wait(0.3)
        finally:
            release.set()
        for done in (retry, *firsts, waiting):
            done.result(5)
    assert fourth_sent.is_set()
