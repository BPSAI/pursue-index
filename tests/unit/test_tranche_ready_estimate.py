"""``pursue_index.tranche_ready.estimate`` -- the record's ``estimate`` block.

Priced by ``release/rates.py`` (``cost_band``, ``CAP_MARGIN``,
``read_judge_rate``) and nothing else, so the record, the poll issue and
``ingest approve`` cannot quote different figures for the same pages.
Release 7's 1,140 pages with the judge at its metered 0.0165/page give the
pinned example's low $36.62 and cap $55 -- ``ceil(low * 1.5)``, not $56.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from pursue_index.release import rates
from pursue_index.tranche_ready.estimate import estimate_block
from pursue_index.tranche_ready.schema import load_schema, validate

_METERED = rates.JudgeRate(usd_per_page=0.0165, label=rates.JUDGE_METERED)
_VECTOR = json.loads(
    (Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "tranche-ready-096ef.json")
    .read_text())
# The one-OCR-page-plus-retry floor, in whole cents, as the consumer reads it.
_FLOOR = 0.21


def test_release_7_pages_reproduce_the_example_low_and_cap() -> None:
    est = estimate_block(1140, [], _METERED)
    assert (est["low_usd"], est["recommended_cap_usd"]) == (36.62, 55.0)
    assert est["recommended_cap_usd"] == math.ceil(est["low_usd"] * (1 + est["cap_margin"]))
    assert (est["basis"], est["partial"], est["judge_figure_label"]) == (
        "page-counted", False, "metered")
    assert est["cap_margin"] == rates.CAP_MARGIN
    assert [s["stage"] for s in est["per_stage"]] == ["ocr", "clean", "judge", "embed"]
    assert [s["low_usd"] for s in est["per_stage"]] == [14.82, 2.96, 18.81, 0.03]
    assert est["per_stage"][2]["low_rate_per_page"] == 0.0165


def test_totals_are_the_sums_of_the_stage_figures_the_record_shows() -> None:
    """The consumer's check holds sum(per_stage.low_usd) to low_usd within a
    cent; ``round(band.low, 2)`` (36.63) would miss the example's 36.62."""
    est = estimate_block(1140, [], _METERED)
    assert est["low_usd"] == round(sum(s["low_usd"] for s in est["per_stage"]), 2)
    assert est["high_usd"] == round(sum(s["high_usd"] for s in est["per_stage"]), 2)


def test_the_worst_case_is_the_rates_table_ceiling() -> None:
    est = estimate_block(1140, [], _METERED)
    band = rates.cost_band(1140, judge=_METERED)
    assert abs(est["high_usd"] - band.high) < 0.05
    assert est["recommended_cap_usd"] < est["max_billable_usd"]
    ocr = est["per_stage"][0]
    assert ocr["high_rate_per_page"] == round(rates.RATES_TABLE["ocr"].high, 6)


def test_table_judge_label_uses_the_schema_spelling() -> None:
    est = estimate_block(10, [], rates.JudgeRate(0.0165, rates.JUDGE_TABLE_ESTIMATE))
    assert est["judge_figure_label"] == "table-estimate"
    assert estimate_block(10, [], None)["judge_figure_label"] == "table-estimate"


def test_fallback_cards_make_it_partial_and_all_fallback_changes_the_basis() -> None:
    est = estimate_block(100, ["a" * 16], _METERED)
    assert (est["partial"], est["basis"], est["fallback_cards"]) == (
        True, "page-counted", ["a" * 16])
    priced = 100 + rates.AVG_PAGES_PER_CARD
    assert abs(est["low_usd"] - rates.cost_band(priced, judge=_METERED).low) < 0.05
    assert estimate_block(0, ["a" * 16], _METERED)["basis"] == "per-card-fallback"


def test_one_page_quotes_the_floored_cap_the_approval_prompt_quotes() -> None:
    """A 1-page tranche's margin cap ($0.05) could not cover one OCR page and
    its retry; the record carries cost_band's floored cap and the ceiling."""
    est = estimate_block(1, [], _METERED)
    band = rates.cost_band(1, judge=_METERED)
    assert est["recommended_cap_usd"] == band.cap == _FLOOR
    assert est["retry_ceiling_usd"] == round(band.ocr_retry_ceiling, 2)
    assert est["max_billable_usd"] == round(band.high + band.ocr_retry_ceiling, 2)
    assert est["high_usd"] < est["recommended_cap_usd"] < est["max_billable_usd"]


def test_one_thousand_pages_keep_the_margin_cap_and_carry_the_band_ceiling() -> None:
    est = estimate_block(1000, [], _METERED)
    band = rates.cost_band(1000, judge=_METERED)
    assert est["recommended_cap_usd"] == band.cap == 49.0
    assert est["retry_ceiling_usd"] == round(band.ocr_retry_ceiling, 2)
    # high_usd is the sum of the rounded stage highs (190.31 against the band's
    # 190.30), and the consumer holds max_billable to high_usd + retry within
    # half a cent, so max_billable follows the record's high, a cent off the band's.
    assert est["max_billable_usd"] == round(est["high_usd"] + est["retry_ceiling_usd"], 2)
    assert abs(est["max_billable_usd"] - (band.high + band.ocr_retry_ceiling)) <= 0.02


@pytest.mark.parametrize("pages", [1, 1000])
def test_the_vendored_schema_accepts_the_record_with_the_new_fields(pages: int) -> None:
    record = copy.deepcopy(_VECTOR)
    record["estimate"] = estimate_block(pages, [], _METERED)
    assert {"retry_ceiling_usd", "max_billable_usd"} <= record["estimate"].keys()
    assert validate(record, load_schema()) == []


@pytest.mark.parametrize("judge", [_METERED, None])
@pytest.mark.parametrize("pages", [1, 2, 10, 1000])
def test_the_estimate_passes_the_consumers_spend_bounds(
    pages: int, judge: rates.JudgeRate | None,
) -> None:
    """Mirrors the consumer's bounds on an estimate carrying the ceiling, so a
    drift on this side is caught here before the consumer refuses it."""
    est = estimate_block(pages, [], judge)
    low, high, cap = est["low_usd"], est["high_usd"], est["recommended_cap_usd"]
    retry, max_billable = est["retry_ceiling_usd"], est["max_billable_usd"]
    margin = low * (1 + est["cap_margin"])
    assert abs(max_billable - (high + retry)) <= 0.005
    assert low <= cap < max_billable
    assert cap >= margin
    assert cap <= max(math.ceil(margin), _FLOOR)
    assert cap == rates.cost_band(pages, judge=judge).cap
