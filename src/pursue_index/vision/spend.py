"""Metered spend for the vision stage's ``--live --budget-usd`` cap.

A cap is only a cap if it is checked against what calls really cost. This
module prices a response from the usage it reports, at the model's rates, and
decides whether the next call may start: it may only when the *worst* a call
can cost still fits in what is left. That worst case is reserved while the call
is in flight, and the response's real cost replaces it. A call that fails, or a
response that reports no usage, is charged its worst case, so a missing number
can never make the run cheaper than it was. A content-filter block is one of
those. The one exception is a call the API turned away before reading it
(``api_billing.was_unread``: throttled, key or model refused, too large,
invalid, or never connected), which is not billed.

The worst case is built the way ``release.rates`` builds its worst case: one
image resized to a 1568px long edge (<= ~1,600 input tokens), a system prompt
under 1,000 tokens, every input token at the cache-write premium, and the
request's full ``max_tokens=2048`` of output.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from pursue_index.api_billing import CheckedCap
from pursue_index.release.rates import CACHE_WRITE_MULTIPLE, WORST_CASE_IMAGE_INPUT_TOKENS

_M = 1_000_000
_MAX_OUTPUT_TOKENS = 2_048  # vision.client._build_request max_tokens
# The image/prompt token ceiling and cache-write premium are Anthropic-billing
# facts shared with the OCR rates table; only the per-model rate is local here.
_WORST_CASE_INPUT_TOKENS = WORST_CASE_IMAGE_INPUT_TOKENS
_CACHE_WRITE_MULTIPLE = CACHE_WRITE_MULTIPLE
_CACHE_READ_MULTIPLE = 0.10


@dataclass(frozen=True)
class ModelRates:
    """USD per million tokens."""

    input: float
    output: float


# Opus-class list rates, held deliberately at the high end: a cap priced from
# rates that are too low would be exceeded, one priced a little high only stops
# a run early. A model not listed is priced at the same ceiling.
_OPUS_CEILING = ModelRates(input=15.00, output=75.00)
RATES_BY_MODEL: dict[str, ModelRates] = {"claude-opus-4-8": _OPUS_CEILING}


# What the same tokens cost at the published list price. For information only:
# the cap is enforced on the ceiling figure above and never reads this table,
# so a stale list rate can misstate a report line but cannot loosen the cap.
LIST_RATES_BY_MODEL: dict[str, ModelRates] = {
    "claude-opus-4-8": ModelRates(input=5.00, output=25.00),
}


def rates_for(model: str) -> ModelRates:
    return RATES_BY_MODEL.get(model, _OPUS_CEILING)


def worst_case_call_usd(model: str) -> float:
    """The most one vision call can cost: full output, all input at cache-write."""
    r = rates_for(model)
    return (
        _WORST_CASE_INPUT_TOKENS * r.input * _CACHE_WRITE_MULTIPLE
        + _MAX_OUTPUT_TOKENS * r.output
    ) / _M


def worst_case_list_usd(model: str) -> float:
    """The worst-case call's tokens priced at list rates; 0.0 for an unlisted model."""
    listed = LIST_RATES_BY_MODEL.get(model)
    if listed is None:
        return 0.0
    return _TokenTotals(
        cache_write=_WORST_CASE_INPUT_TOKENS, output=_MAX_OUTPUT_TOKENS
    ).cost_usd(listed)


@dataclass
class _TokenTotals:
    """Metered tokens by billing class, so any rate table can price them."""

    plain: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0

    def add(self, other: _TokenTotals) -> None:
        self.plain += other.plain
        self.cache_write += other.cache_write
        self.cache_read += other.cache_read
        self.output += other.output

    def cost_usd(self, r: ModelRates) -> float:
        return (
            self.plain * r.input
            + self.cache_write * r.input * _CACHE_WRITE_MULTIPLE
            + self.cache_read * r.input * _CACHE_READ_MULTIPLE
            + self.output * r.output
        ) / _M


def _usage_tokens(usage: Mapping[str, object] | None) -> _TokenTotals | None:
    """The usage's token counts; None when absent or all zero (never a free call)."""
    if not usage:
        return None
    totals = _TokenTotals(
        plain=_tokens(usage, "input_tokens"),
        cache_write=_tokens(usage, "cache_creation_input_tokens"),
        cache_read=_tokens(usage, "cache_read_input_tokens"),
        output=_tokens(usage, "output_tokens"),
    )
    if not (totals.plain or totals.cache_write or totals.cache_read or totals.output):
        return None
    return totals


def _tokens(usage: Mapping[str, object], key: str) -> int:
    value = usage.get(key, 0)
    return value if isinstance(value, int) and value > 0 else 0


def usage_cost_usd(model: str, usage: Mapping[str, object] | None) -> float | None:
    """Real cost of one response from its reported usage; None when absent."""
    totals = _usage_tokens(usage)
    return None if totals is None else totals.cost_usd(rates_for(model))


def list_usage_cost_usd(model: str, usage: Mapping[str, object] | None) -> float | None:
    """The same usage at list rates; None when absent or the model has no list rate."""
    listed = LIST_RATES_BY_MODEL.get(model)
    totals = _usage_tokens(usage)
    return None if listed is None or totals is None else totals.cost_usd(listed)


_USAGE_FIELDS = {
    "input_tokens": "plain",
    "cache_creation_input_tokens": "cache_write",
    "cache_read_input_tokens": "cache_read",
    "output_tokens": "output",
}


@dataclass
class KindTally:
    """What one kind of item really used, from the responses that reported usage.

    A call with no usable report is charged its worst case by the cap, but it
    adds nothing here: a cost history built from worst-case stand-ins would
    overstate every later estimate. ``reported`` names the token classes some
    response carried, so a class none did is absent (null), never zero.
    """

    tokens: _TokenTotals = field(default_factory=_TokenTotals)
    calls: int = 0  # responses that reported usage
    reported: set[str] = field(default_factory=set)
    list_costs: list[float | None] = field(default_factory=list)  # per settled call, in order


@dataclass
class SpendBudget(CheckedCap):
    """Spend against a hard cap: reserve before a call, settle after it."""

    cap_usd: float
    model: str
    worst_case_usd: float | None = None
    spent_usd: float = 0.0
    reserved_usd: float = 0.0  # the part of spent_usd held for the call in flight
    tokens: _TokenTotals = field(default_factory=_TokenTotals)  # metered, for list pricing
    max_call_usd: float = 0.0
    by_kind: dict[str, KindTally] = field(default_factory=dict)  # reporting only

    def _worst(self) -> float:
        """The modeled worst case, or the dearest call seen if that was higher.

        The modeled ceiling rests on billing assumptions (image downscale,
        prompt size). A call that costs more than it has proved the model
        wrong, so no later call is allowed to start on the lower figure.
        """
        modeled = self.worst_case_usd
        if modeled is None:
            modeled = worst_case_call_usd(self.model)
        return max(modeled, self.max_call_usd)

    def can_start(self) -> bool:
        """True iff a worst-case call still fits under the cap."""
        return self.spent_usd + self._worst() <= self.cap_usd

    def reserve(self) -> None:
        """Charge the worst case before the call is made."""
        self.reserved_usd = self._worst()
        self.spent_usd += self.reserved_usd

    def settle(
        self, usage: Mapping[str, object] | None, *, unbilled: bool = False,
        kind: str | None = None,
    ) -> None:
        """Replace the reservation with the response's real cost.

        ``None`` (a failed call, or no usage reported) keeps the worst case.
        ``unbilled`` (the API refused the call) gives the reservation back.
        ``kind`` only files the response's usage under its kind for the cost
        record; it never touches the cap.
        """
        if unbilled:
            self.spent_usd -= self.reserved_usd
            self.reserved_usd = 0.0
            return
        totals = _usage_tokens(usage)
        if kind is not None:
            tally = self.by_kind.setdefault(kind, KindTally())
            listed = LIST_RATES_BY_MODEL.get(self.model)
            if totals is None or usage is None:
                tally.list_costs.append(None)
            else:
                tally.tokens.add(totals)
                tally.calls += 1
                tally.reported |= {
                    name for key, name in _USAGE_FIELDS.items() if isinstance(usage.get(key), int)
                }
                tally.list_costs.append(None if listed is None else totals.cost_usd(listed))
        if totals is None:
            # No usable report: the cap charges the worst case, and so do the tokens.
            totals = _TokenTotals(
                cache_write=_WORST_CASE_INPUT_TOKENS, output=_MAX_OUTPUT_TOKENS
            )
            cost = self._worst()
        else:
            cost = totals.cost_usd(rates_for(self.model))
        self.tokens.add(totals)
        self.max_call_usd = max(self.max_call_usd, cost)
        self.spent_usd += cost - self.reserved_usd
        self.reserved_usd = 0.0

    @property
    def spent_list_usd(self) -> float:
        """The settled tokens priced at list rates; reporting only, never the cap."""
        listed = LIST_RATES_BY_MODEL.get(self.model)
        return 0.0 if listed is None else self.tokens.cost_usd(listed)

    @property
    def list_priced(self) -> bool:
        """Whether ``spent_list_usd`` means anything (the model has a list rate)."""
        return self.model in LIST_RATES_BY_MODEL
