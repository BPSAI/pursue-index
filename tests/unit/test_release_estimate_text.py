"""The rendered per-page estimate every cost surface shares (R7C.5).

``estimate_lines`` turns counted pages, the cards that fell back to the
per-card guess, and the judge rate into operator-facing lines: the low/high
band, the recommended cap, the judge figure with its label, and -- when any
card fell back -- which ones, with the figure marked partial. A rates table
with no room for a cap renders an error in place of a cap.
"""

from __future__ import annotations

import pytest

from pursue_index.release import rates
from pursue_index.release.estimate_text import estimate_lines, estimate_record
from pursue_index.release.rates import (
    JUDGE_METERED,
    JUDGE_TABLE_ESTIMATE,
    JudgeRate,
    StageRate,
    cost_band,
)


def _text(**kw) -> str:
    return "\n".join(estimate_lines(**kw))


def test_full_count_shows_band_cap_and_table_label() -> None:
    band = cost_band(1_140)
    text = _text(pages=1_140, fallback_card_ids=[], judge=None)
    assert f"${band.low:,.2f}" in text
    assert f"${band.high:,.2f}" in text
    assert f"${band.cap:,.0f}" in text
    assert "1,140 pages" in text
    assert JUDGE_TABLE_ESTIMATE in text
    assert JUDGE_METERED not in text
    assert "partial" not in text.lower()


def test_metered_judge_is_labeled_metered() -> None:
    text = _text(pages=10, fallback_card_ids=[], judge=JudgeRate(0.02, JUDGE_METERED))
    assert "(metered)" in text
    assert JUDGE_TABLE_ESTIMATE not in text


def test_fallback_cards_are_named_and_the_figure_is_partial() -> None:
    text = _text(pages=111, fallback_card_ids=["deadbeef00000001"], judge=None)
    assert "partial" in text.lower()
    assert "deadbeef00000001" in text
    assert f"{rates.AVG_PAGES_PER_CARD} pages" in text


def test_rates_table_without_cap_room_renders_an_error_not_a_cap(monkeypatch) -> None:
    monkeypatch.setattr(rates, "RATES_TABLE", {"ocr": StageRate(low=0.1, high=0.1)})
    text = _text(pages=100, fallback_card_ids=[], judge=None)
    assert "error" in text.lower()
    assert "cap $" not in text.lower()


def test_band_carries_the_ocr_retry_ceiling() -> None:
    """Priced pages x the OCR retry's worst case, fallback pages included."""
    assert cost_band(1_000).ocr_retry_ceiling == pytest.approx(1_000 * rates.OCR_RETRY_WORST_USD)
    partial = cost_band(5, fallback_card_ids=["deadbeef00000001"])
    expected = (5 + rates.AVG_PAGES_PER_CARD) * rates.OCR_RETRY_WORST_USD
    assert partial.ocr_retry_ceiling == pytest.approx(expected)


def test_headline_calls_high_the_first_attempt_and_a_retry_line_follows() -> None:
    lines = estimate_lines(pages=1_000, fallback_card_ids=[], judge=None)
    assert lines[0] == (
        "**Est. cost:** $32.13 low to $190.30 expected high (first attempt) over "
        "1,000 pages · recommended cap $49"
    )
    assert lines[1] == (
        "* retry ceiling: up to +$132.71 if every OCR page is retried (first request "
        "plus retry, about $0.20/page for OCR); the most this tranche can bill is $323.01"
    )
    assert lines[2].startswith("* per stage (low-expected high): OCR $13.00-$71.27")


def test_no_line_calls_the_high_figure_the_worst_case() -> None:
    for kw in (
        {"pages": 1, "fallback_card_ids": []},
        {"pages": 1_000, "fallback_card_ids": []},
        {"pages": 111, "fallback_card_ids": ["deadbeef00000001"]},
    ):
        text = _text(judge=None, **kw)
        assert "worst case" not in text.lower()
        assert "expected high (first attempt)" in text


def test_partial_band_still_shows_the_retry_line() -> None:
    text = _text(pages=111, fallback_card_ids=["deadbeef00000001"], judge=None)
    assert "**Est. cost (partial):**" in text
    assert "* retry ceiling: up to +$" in text
    assert "deadbeef00000001" in text


def test_error_band_has_no_retry_line(monkeypatch) -> None:
    monkeypatch.setattr(rates, "RATES_TABLE", {"ocr": StageRate(low=0.1, high=0.1)})
    text = _text(pages=100, fallback_card_ids=[], judge=None)
    assert "error" in text.lower()
    assert "retry ceiling" not in text


def test_record_carries_the_retry_ceiling_and_the_most_billable() -> None:
    record = estimate_record(pages=1_000, fallback_card_ids=[], judge=None)
    assert record["high_usd"] == 190.30
    assert record["retry_ceiling_usd"] == 132.71
    assert record["max_billable_usd"] == 323.01


def test_error_record_has_no_retry_fields(monkeypatch) -> None:
    monkeypatch.setattr(rates, "RATES_TABLE", {"ocr": StageRate(low=0.1, high=0.1)})
    record = estimate_record(pages=100, fallback_card_ids=[], judge=None)
    assert "error" in record
    assert "retry_ceiling_usd" not in record


def test_a_cents_cap_on_a_tiny_tranche_is_shown_in_cents() -> None:
    band = cost_band(1)
    text = _text(pages=1, fallback_card_ids=[], judge=None)
    assert f"recommended cap ${band.cap:.2f}" in text
