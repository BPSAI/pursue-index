"""The tranche-ready record's ``estimate`` block (``$defs/estimate``).

A projection of ``release.rates.cost_band`` -- the same pricing the poll
issue and ``ingest approve`` quote -- into the schema's shape: per-stage
per-page rates and totals, the low and expected-high totals, the OCR retry
ceiling and the most the tranche can bill, and the recommended cap. Nothing is
priced here.

``high_usd`` prices each OCR page at its first request; ``retry_ceiling_usd``
is the band's ``ocr_retry_ceiling`` (every priced page retried once) and
``max_billable_usd`` is ``high_usd`` plus it. The cap is ``cost_band``'s:
``ceil(low * (1 + CAP_MARGIN))``, never below one OCR page plus its retry
(``rates.OCR_PAGE_WITH_RETRY_USD`` in whole cents), and strictly below
``max_billable_usd`` -- so a 1-page record quotes the $0.21 the approval
prompt quotes, which sits above ``high_usd``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pursue_index.release import rates

__all__ = ["estimate_block"]

_LABELS = {rates.JUDGE_METERED: "metered", rates.JUDGE_TABLE_ESTIMATE: "table-estimate"}


def _per_page(judge: rates.JudgeRate | None) -> dict[str, rates.StageRate]:
    """The rates ``cost_band`` priced with: the table, judge low overridden."""
    table = dict(rates.RATES_TABLE)
    if judge is not None and "judge" in table:
        table["judge"] = rates.StageRate(low=judge.usd_per_page, high=table["judge"].high)
    return table


def estimate_block(
    counted_pages: int, fallback_card_ids: Sequence[str], judge: rates.JudgeRate | None,
) -> dict[str, Any]:
    """``counted_pages`` plus the per-card guess for each fallback card, priced."""
    band = rates.cost_band(counted_pages, fallback_card_ids=fallback_card_ids, judge=judge)
    per_page = _per_page(judge)
    stages = [
        {
            "stage": name,
            "low_rate_per_page": round(per_page[name].low, 6),
            "high_rate_per_page": round(per_page[name].high, 6),
            "low_usd": round(stage.low, 2),
            "high_usd": round(stage.high, 2),
        }
        for name, stage in band.stages.items()
    ]
    # Totals are the sums of the per-stage figures the record shows, so the
    # record adds up (the consumer's check holds the stage sum to low_usd
    # within a cent). The cap is cost_band's formula, with its OCR floor, over
    # that low: the consumer holds the cap to the low it reads, and the summed
    # low can sit a cent off band.low (36.62 vs 36.63 on 1,140 pages).
    low = round(sum(s["low_usd"] for s in stages), 2)
    high = round(sum(s["high_usd"] for s in stages), 2)
    retry = round(band.ocr_retry_ceiling, 2)
    floor = rates.OCR_PAGE_WITH_RETRY_USD if band.ocr_retry_ceiling > 0 else 0.0
    return {
        "basis": "per-card-fallback" if counted_pages == 0 and band.partial else "page-counted",
        "partial": band.partial,
        "judge_figure_label": _LABELS.get(band.judge_label, "table-estimate"),
        "cap_margin": rates.CAP_MARGIN,
        "low_usd": low,
        "high_usd": high,
        "recommended_cap_usd": float(rates.recommended_cap(low, high, floor=floor)),
        "retry_ceiling_usd": retry,
        "max_billable_usd": round(high + retry, 2),
        "fallback_cards": list(fallback_card_ids),
        "per_stage": stages,
    }
