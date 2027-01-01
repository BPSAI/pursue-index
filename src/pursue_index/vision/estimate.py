"""What describing a set of items would cost, for the no-spend previews.

Estimates only. The spend gate never reads this module; it enforces the worst
case per call (``vision.spend.worst_case_call_usd``). Two numbers, never blended
(the shared estimator, ``vendor.cost_estimate``): *expected* is the run's cost at
list rates, from history (or, with too little of it, the prior formula below and
a probe); the *cap* is the ceiling-rate worst case the ``--budget-usd`` gate holds.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pursue_index.vendor.cost_estimate import CostRecordError, Estimate, Plan, plan, read_records
from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.spend import (
    LIST_RATES_BY_MODEL,
    ModelRates,
    rates_for,
    worst_case_call_usd,
)

# The prior formula: one image (<= ~1,600 input tokens) and a description. Measured
# on real video-keyframe runs: input averaged about 1,600 tokens (confirming the
# figure below) and output averaged about 575 tokens. Other kinds keep the
# 800-token default output.
_TYPICAL_INPUT_TOKENS = 1_600
_TYPICAL_OUTPUT_TOKENS = 800
_TYPICAL_OUTPUT_TOKENS_BY_KIND = {VIDEO_KEYFRAME: 575}

KIND_LABELS = {
    "img_card": "image cards",
    "image_only_page": "image-only PDF pages",
    VIDEO_KEYFRAME: "video keyframes",
}


def _typical_call_usd(r: ModelRates, kind: str | None = None) -> float:
    out = _TYPICAL_OUTPUT_TOKENS_BY_KIND.get(kind, _TYPICAL_OUTPUT_TOKENS)
    return (_TYPICAL_INPUT_TOKENS * r.input + out * r.output) / 1_000_000


def estimate_cost_usd(page_count: int, model: str = VISION_MODEL, kind: str | None = None) -> float:
    """Typical-call cost of ``page_count`` pages (an estimate, not a cap)."""
    return page_count * _typical_call_usd(rates_for(model), kind)


def worst_case_usd(page_count: int, model: str = VISION_MODEL) -> float:
    return page_count * worst_case_call_usd(model)


def typical_list_call_usd(model: str = VISION_MODEL, kind: str | None = None) -> float | None:
    """One typical call at list price; None when the model has no list rate."""
    listed = LIST_RATES_BY_MODEL.get(model)
    return None if listed is None else _typical_call_usd(listed, kind)


@dataclass(frozen=True)
class EstimateLine:
    """One kind of item: how many, on how many cards, and what they would cost."""

    kind: str
    cards: int
    items: int

    @property
    def label(self) -> str:
        return KIND_LABELS.get(self.kind, self.kind)

    @property
    def typical_usd(self) -> float:
        return estimate_cost_usd(self.items, kind=self.kind)

    @property
    def worst_case_usd(self) -> float:
        return worst_case_usd(self.items)


def itemise(items: Iterable[EligibleItem]) -> list[EstimateLine]:
    """One line per kind of item, in order of first appearance."""
    cards_by_kind: OrderedDict[str, list[str]] = OrderedDict()
    for item in items:
        cards_by_kind.setdefault(item.kind, []).append(item.card_id)
    return [
        EstimateLine(kind=kind, cards=len(set(ids)), items=len(ids))
        for kind, ids in cards_by_kind.items()
    ]


def task_type(kind: str) -> str:
    """The cost-record task type for a kind of item (``video_keyframe`` -> ``vision-video-keyframe``)."""
    return "vision-" + kind.replace("_", "-")


def prior_per_item_usd(kind: str | None, model: str = VISION_MODEL) -> float | None:
    """The prior formula at list rates, used until history or a probe replaces it."""
    return typical_list_call_usd(model, kind)


def load_history(path: Path) -> list[dict[str, Any]]:
    """Every record in the cost history; a missing file means no history."""
    if not path.exists():
        return []
    try:
        return read_records(path)
    except (OSError, UnicodeDecodeError) as exc:
        raise CostRecordError(
            f"{path} cannot be read as a cost history ({type(exc).__name__}). Why: a "
            "history is a readable UTF-8 JSONL file. Fix: repair the path or remove it. "
            "Bypass: none -- a history that cannot be read is not guessed at."
        ) from exc


def plan_kind(
    kind: str, items: int, history: list[dict[str, Any]], model: str = VISION_MODEL
) -> Plan | None:
    """The estimate and probe decision for ``items`` of ``kind``; None for a model with no list rate.

    ``plan`` is called without ``no_probe``: this repo has no audited bypass writer,
    so a run on a prior always probes.
    """
    listed = LIST_RATES_BY_MODEL.get(model)
    prior = prior_per_item_usd(kind, model)
    if listed is None or prior is None:
        return None
    return plan(
        task_type(kind), model, items, history,
        prior_per_item=prior, ceiling_per_item=worst_case_call_usd(model),
        list_rates=(listed.input, listed.output),
    )


def expected_line(est: Estimate, *, with_basis: bool = True) -> str:
    """``expected $X (from N runs, list rates; $lo-$hi)`` with the basis spelled out."""
    src = f"from a {est.history_n}-item probe" if est.expected_basis == "probe" else (
        f"from {est.history_n} runs"
    )
    line = (
        f"expected ${est.expected_usd:,.2f} ({src}, list rates; "
        f"${est.expected_lo_usd:,.2f}-${est.expected_hi_usd:,.2f})"
    )
    if with_basis:
        line += f" expected_basis {est.expected_basis}, history_n {est.history_n}"
    return line


def cap_line(est: Estimate) -> str:
    return f"cap ${est.cap_usd:,.2f} (hard stop, ceiling rates)"
