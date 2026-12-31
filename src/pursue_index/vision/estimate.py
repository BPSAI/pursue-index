"""What describing a set of items would cost, for the no-spend previews.

Estimates only. The spend gate never reads this module; it enforces the worst
case per call (``vision.spend.worst_case_call_usd``). The typical figure uses
the same ceiling rates the ``--budget-usd`` cap is metered at, so it can be
compared with a budget directly; the list-price figure is the same tokens at
the published price.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass

from pursue_index.vision.client import VISION_MODEL
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, EligibleItem
from pursue_index.vision.spend import (
    LIST_RATES_BY_MODEL,
    ModelRates,
    rates_for,
    worst_case_call_usd,
)

# A typical call: one image (<= ~1,600 input tokens) and a description. Measured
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
