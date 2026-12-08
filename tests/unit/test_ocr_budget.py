"""The OCR cost cap holds while requests are in flight and when they fail.

The page client is the real one, over a fake SDK client: what has to be counted
is each request sent, retries included.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
from PIL import Image

from pursue_index.config import settings
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr.budget import (
    MAX_CALL_USD,
    BudgetReachedError,
    BudgetStoppedError,
    OcrBudget,
    budget_for,
)
from tests.support.ocr_sdk import PAGE_USD, Sdk, answer, install_sdk, usage


def status_error(status: int, message: str = "scripted") -> anthropic.APIStatusError:
    response = SimpleNamespace(status_code=status, headers={}, request=None)
    return anthropic.APIStatusError(message, response=response, body=None)  # type: ignore[arg-type]


def timeout() -> anthropic.APITimeoutError:
    return anthropic.APITimeoutError(request=None)  # type: ignore[arg-type]


@pytest.fixture
def sdk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Sdk:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    return install_sdk(monkeypatch)


def _budget(cap: float) -> OcrBudget:
    budget = budget_for("llm", cap)
    assert budget is not None
    return budget


def _page(number: int = 1) -> Image.Image:
    return Image.new("RGB", (number, 1))


def _read(budget: OcrBudget, pages: int, threads: int = 16) -> list[Any]:
    def one(number: int) -> Any:
        try:
            return ocr_llm.ocr_image(_page(number), budget)
        except BudgetReachedError as exc:
            return exc

    with ThreadPoolExecutor(threads) as pool:
        return list(pool.map(one, range(1, pages + 1)))


def test_spend_is_metered_from_usage_at_the_pinned_prices(sdk: Sdk) -> None:
    sdk.script = [answer(usage(
        input_tokens=100, output_tokens=200,
        cache_read_input_tokens=300, cache_creation_input_tokens=400,
    ))]
    budget = _budget(1.0)
    ocr_llm.ocr_image(_page(), budget)
    expected = (100 * 3.00 + 200 * 15.00 + 300 * 0.30 + 400 * 3.75) / 1e6
    assert budget.spent_usd == pytest.approx(expected)
    ocr_llm.ocr_image(_page(), budget)
    assert budget.spent_usd == pytest.approx(expected), "a cached page is free"


def test_the_cheaper_model_is_metered_at_its_own_price(
    sdk: Sdk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ocr_llm_model", "claude-haiku-4-5")
    budget = _budget(1.0)
    ocr_llm.ocr_image(_page(), budget)
    assert budget.spent_usd == pytest.approx((1_000 * 1.00 + 1_000 * 5.00) / 1e6)


def test_a_call_never_costs_more_than_its_reservation() -> None:
    """The reservation is what makes the cap hold, so it must be an upper bound.
    An image is at most 1,600 tokens; English text has over 3 characters each."""
    request = ocr_llm._build_request("")
    prompt_tokens = len(str(request["system"]) + str(request["messages"])) / 3
    worst = (1_600 + prompt_tokens) * 3.75 + request["max_tokens"] * 15.00
    assert worst / 1e6 <= MAX_CALL_USD


@pytest.mark.parametrize("output_tokens", [200, 8_192])
def test_the_cap_is_passed_by_at_most_one_page(output_tokens: int, sdk: Sdk) -> None:
    sdk.delay = 0.001
    page_usd = (1_000 * 3.00 + output_tokens * 15.00) / 1e6
    sdk.script = [answer(usage(output_tokens=output_tokens)) for _ in range(400)]
    cap = 0.8618
    budget = _budget(cap)

    def check_reservations(live: int) -> None:
        assert live == 1 or budget.spent_usd + (live - 1) * MAX_CALL_USD <= cap + 1e-9

    sdk.on_send = check_reservations
    results = _read(budget, pages=400)
    assert sdk.peak > 1
    assert cap <= budget.spent_usd <= cap + page_usd + 1e-9
    assert budget.spent_usd == pytest.approx(sdk.sent * page_usd)
    assert budget.reached
    assert {type(r) for r in results} == {tuple, BudgetReachedError}


@pytest.mark.parametrize(
    "failure", [timeout(), status_error(500), status_error(400, "Output blocked")]
)
def test_a_failed_call_is_counted_at_worst_case(failure: Exception, sdk: Sdk) -> None:
    sdk.script = [failure] * 3
    budget = _budget(10.0)
    with pytest.raises((anthropic.APIError, ocr_llm.ContentFilterError)):
        ocr_llm.ocr_image(_page(), budget)
    assert budget.spent_usd == pytest.approx(sdk.sent * MAX_CALL_USD)


def test_a_retried_page_pays_for_the_attempt_that_failed(sdk: Sdk) -> None:
    sdk.script = [timeout()]
    budget = _budget(10.0)
    ocr_llm.ocr_image(_page(), budget)
    assert budget.spent_usd == pytest.approx(MAX_CALL_USD + PAGE_USD)


def test_no_retry_is_sent_once_the_cap_is_reached(sdk: Sdk) -> None:
    sdk.script = [timeout()]
    with pytest.raises(BudgetReachedError):
        ocr_llm.ocr_image(_page(), _budget(0.05))
    assert sdk.sent == 1


@pytest.mark.parametrize("status", [429, 529])
def test_a_throttled_call_costs_nothing(status: int, sdk: Sdk) -> None:
    """It was turned away before any work, and one page may be throttled often."""
    sdk.script = [status_error(status)] * 4
    budget = _budget(10.0)
    ocr_llm.ocr_image(_page(), budget)
    assert sdk.sent == 5
    assert budget.spent_usd == pytest.approx(PAGE_USD)


@pytest.mark.parametrize("used", [None, usage(input_tokens=0, output_tokens=0)])
def test_an_answer_without_usage_is_counted_at_worst_case(used: object) -> None:
    budget = _budget(10.0)
    response = answer(used)
    assert budget.charge(lambda: response) is response
    assert budget.spent_usd == pytest.approx(MAX_CALL_USD)


def test_a_stopped_budget_releases_the_pages_waiting_for_room(sdk: Sdk) -> None:
    """Ctrl-C: a page that was still waiting must not be sent afterwards."""
    budget = _budget(0.05)
    started, release = threading.Event(), threading.Event()

    def slow() -> Any:
        started.set()
        assert release.wait(5)
        return answer(usage())

    with ThreadPoolExecutor(2) as pool:
        in_flight = pool.submit(budget.charge, slow)
        assert started.wait(5)
        waiting = pool.submit(ocr_llm.ocr_image, _page(), budget)
        budget.stop()
        try:
            with pytest.raises(BudgetStoppedError):
                waiting.result(5)
        finally:
            release.set()
        in_flight.result(5)
    assert sdk.sent == 0
    assert budget.spent_usd == pytest.approx(PAGE_USD), "the page in flight is still counted"
