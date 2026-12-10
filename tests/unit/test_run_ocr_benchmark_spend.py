"""Tests for the OCR benchmark harness's spend accounting.

Issue #198: every call is priced at the invoked model's rate, a hard spend
cap refuses the call that could pass it, and failed, retried or
unparseable calls are still charged what they cost.

The Anthropic SDK is faked throughout; nothing here makes a network call.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import _ocr_benchmark_llm as obl  # noqa: E402
import run_ocr_benchmark as rb  # noqa: E402

from pursue_index.ocr import llm as ocr_llm  # noqa: E402
from tests.support.ocr_benchmark_fakes import (  # noqa: E402
    FIXTURE_PDF,
    _FakeAnthropic,
    _FakeMessage,
    _FakeMessages,
)


# ---------------------------------------------------------------------------
# #198 — price from the invoked model, a hard spend cap
# ---------------------------------------------------------------------------
def _images(n: int) -> list:
    from pdf2image import convert_from_path

    return convert_from_path(str(FIXTURE_PDF), dpi=72)[:n]


def test_the_truth_pass_is_priced_at_the_resolved_models_rate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(ocr_llm, "_get_anthropic_client", lambda: _FakeAnthropic())
    monkeypatch.setattr(ocr_llm, "_cache_dir", lambda: tmp_path)
    truth = rb.candidate_for_model("claude-sonnet-4-6")
    rows = obl.run_llm(_images(1), truth)
    # 1200 input and 400 output tokens at $3 and $15 per million, not Haiku's $1 and $5.
    assert rows[0]["cost_usd"] == pytest.approx(1200 / 1e6 * 3.0 + 400 / 1e6 * 15.0)


def test_the_budget_refuses_a_call_that_could_pass_the_cap() -> None:
    budget = rb.Budget(cap_usd=0.01)
    budget.reserve(0.01)  # exactly at the cap is allowed
    budget.add(0.008)
    with pytest.raises(rb.CapReachedError, match="hard cap"):
        budget.reserve(0.003)
    rb.Budget().reserve(1e9)  # no cap, never refused


def test_run_llm_stops_before_the_call_that_would_pass_the_cap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake = _FakeAnthropic()
    monkeypatch.setattr(ocr_llm, "_get_anthropic_client", lambda: fake)
    monkeypatch.setattr(ocr_llm, "_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(obl, "LLM_CALL_DELAY_S", 0)
    truth = rb.candidate_for_model("claude-haiku-4-5")
    per_page = obl.page_reserve_usd(truth)
    with pytest.raises(rb.CapReachedError):
        obl.run_llm(_images(3), truth, rb.Budget(cap_usd=per_page * 0.5))
    assert fake.messages.calls == []  # refused before any paid call
    # Room for one page's reserve, not for a second's on top of the first's real cost.
    budget = rb.Budget(cap_usd=per_page * 1.01)
    with pytest.raises(rb.CapReachedError):
        obl.run_llm(_images(3), truth, budget)
    assert len(fake.messages.calls) == 1
    assert budget.spent_usd > 0


def test_the_budget_checks_against_the_costliest_call_so_far() -> None:
    budget = rb.Budget(cap_usd=0.05)
    budget.add(0.03)  # a dense page cost far more than its estimate
    with pytest.raises(rb.CapReachedError, match=r"could cost \$0\.0300"):
        budget.reserve(0.001)


def test_a_call_that_raises_is_charged_its_estimate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def boom(img, candidate):
        raise RuntimeError("billed, then failed")

    monkeypatch.setattr(obl, "_llm_one", boom)
    truth = rb.candidate_for_model("claude-haiku-4-5")
    budget = rb.Budget(cap_usd=1.0)
    with pytest.raises(RuntimeError, match="billed"):
        obl.run_llm(_images(1), truth, budget)
    assert budget.spent_usd == pytest.approx(obl.page_reserve_usd(truth))


def test_cache_writes_are_priced() -> None:
    truth = rb.candidate_for_model("claude-sonnet-4-6")
    cost = obl._llm_cost({"cache_creation": 1_000_000}, truth)
    assert cost == pytest.approx(3.0 * 1.25)


def test_a_billed_failure_is_charged_its_real_cost(monkeypatch: pytest.MonkeyPatch) -> None:
    def billed_then_failed(img, candidate):
        exc = RuntimeError("parse failed after billing")
        exc.benchmark_cost_usd = 0.25  # type: ignore[attr-defined]
        raise exc

    monkeypatch.setattr(obl, "_llm_one", billed_then_failed)
    budget = rb.Budget(cap_usd=10.0)
    with pytest.raises(RuntimeError):
        obl.run_llm(_images(1), rb.candidate_for_model("claude-haiku-4-5"), budget)
    assert budget.spent_usd == pytest.approx(0.25)


def test_an_unbilled_failure_is_charged_the_costliest_call_so_far(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(img, candidate):
        raise RuntimeError("no response")

    monkeypatch.setattr(obl, "_llm_one", boom)
    budget = rb.Budget(cap_usd=10.0)
    budget.add(0.5)
    with pytest.raises(RuntimeError):
        obl.run_llm(_images(1), rb.candidate_for_model("claude-haiku-4-5"), budget)
    assert budget.spent_usd == pytest.approx(1.0)


def test_a_billed_response_that_fails_to_parse_carries_its_cost(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(ocr_llm, "_get_anthropic_client", lambda: _FakeAnthropic())
    monkeypatch.setattr(ocr_llm, "_cache_dir", lambda: tmp_path)

    def bad_parse(raw):
        raise ValueError("unparseable")

    monkeypatch.setattr(ocr_llm, "parse_response", bad_parse)
    truth = rb.candidate_for_model("claude-sonnet-4-6")
    with pytest.raises(ValueError) as exc:
        obl._llm_one(_images(1)[0], truth)
    assert exc.value.benchmark_cost_usd == pytest.approx(1200 / 1e6 * 3.0 + 400 / 1e6 * 15.0)


class _TruncatedOnceMessages(_FakeMessages):
    """The first reply is cut off at its limit, so the page is asked for again."""

    def create(self, **kwargs: Any) -> _FakeMessage:
        reply = super().create(**kwargs)
        reply.stop_reason = "max_tokens" if len(self.calls) == 1 else "end_turn"  # type: ignore[attr-defined]
        return reply


def test_a_page_asked_for_twice_is_charged_for_both_requests(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _FakeAnthropic()
    client.messages = _TruncatedOnceMessages('{"text": "page text", "confidence": 90}')
    monkeypatch.setattr(ocr_llm, "_get_anthropic_client", lambda: client)
    monkeypatch.setattr(ocr_llm, "_cache_dir", lambda: tmp_path)
    truth = rb.candidate_for_model("claude-sonnet-4-6")
    *_, usage, cost = obl._llm_one(_images(1)[0], truth)
    assert len(client.messages.calls) == 2
    assert usage["output_tokens"] == 800
    assert cost == pytest.approx(2 * (1200 / 1e6 * 3.0 + 400 / 1e6 * 15.0))
