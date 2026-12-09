"""The cost cap for one OCR run, shared by every page of every open card.

Same rule as ``clean.page_loop``. The cost of a request is unknown while it is
in flight, so it reserves the most it could cost, and another starts only while
spend plus reservations is within the cap. Near the cap that narrows to one
request at a time, so a run passes the cap by at most one request.

The unit is a request, not a page: a page whose first attempt timed out may be
billed for it, so the attempt is counted and the retry has to find room again.
Pages read from the cache send nothing and are never held back.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Callable
from typing import Any

from pursue_index.api_billing import require_cap, was_unread
from pursue_index.config import settings
from pursue_index.model_rates import HAIKU_4_5, SONNET_4_6, ModelRates
from pursue_index.release.rates import RATES_TABLE

# ``auto`` calls the API for any page its primary engine is unsure of.
PAID_ENGINES = ("llm", "llm-dots", "auto")

_RATES = {"claude-sonnet-4-6": SONNET_4_6, "claude-haiku-4-5": HAIKU_4_5}

# Largest image, full prompt at the cache-write price, full ``max_tokens``, all
# at Sonnet's prices, the highest in ``_RATES``.
MAX_CALL_USD = RATES_TABLE["ocr"].high


class BudgetOptionError(ValueError):
    """A paid engine was asked for without a cap that can be enforced."""


class BudgetReachedError(RuntimeError):
    """The cap was reached, so this request was not sent."""


class BudgetStoppedError(RuntimeError):
    """The run was interrupted, so this request was not sent."""


def _cost_usd(usage: Any, rates: ModelRates) -> float:
    """What a response cost; the worst case if it does not say."""

    def tokens(name: str) -> int:
        return getattr(usage, name, 0) or 0

    cost = (
        tokens("input_tokens") * rates.input
        + tokens("output_tokens") * rates.output
        + tokens("cache_read_input_tokens") * rates.cache_read
        + tokens("cache_creation_input_tokens") * rates.cache_write_5m
    ) / 1_000_000
    return cost or MAX_CALL_USD


class OcrBudget:
    """Spend against a cap. Safe to share between page threads.

    ``retry_refused`` lets the run pay again for pages the content filter blocked
    in an earlier one.
    """

    def __init__(self, cap_usd: float, rates: ModelRates, retry_refused: bool = False) -> None:
        self.cap_usd = require_cap(cap_usd, "the OCR cap")
        self.spent_usd = 0.0
        self.retry_refused = retry_refused
        self._retried: set[str] = set()
        self._rates = rates
        self._in_flight = 0
        self._stopped = False
        self._changed = threading.Condition()

    @property
    def reached(self) -> bool:
        return self.spent_usd >= self.cap_usd

    def describe_stop(self) -> str:
        return f"Cost cap ${self.cap_usd:.4f} reached (running ${self.spent_usd:.4f})"

    def stop(self) -> None:
        """Send nothing more, including requests now waiting for room."""
        with self._changed:
            self._stopped = True
            self._changed.notify_all()

    def may_retry(self, page_key: str) -> bool:
        """Whether to send a page that was refused before: once per run, so
        identical pages are not each paid for."""
        with self._changed:
            if not self.retry_refused or page_key in self._retried:
                return False
            self._retried.add(page_key)
            return True

    def charge(self, send: Callable[[], Any]) -> Any:
        """Return ``send()``, one API request, once there is room for it.

        A request that fails is counted at its worst case, because it may have
        been billed; a content-filter block is one of those. One that was turned
        away unread (``api_billing.was_unread``: throttled, its key or model
        rejected, too large, or invalid) costs nothing.
        """
        self._reserve()
        cost = MAX_CALL_USD
        try:
            response = send()
            cost = _cost_usd(response.usage, self._rates)
            return response
        except Exception as exc:
            if was_unread(exc):
                cost = 0.0
            raise
        finally:
            self._settle(cost)

    def _has_room(self) -> bool:
        reserved = self._in_flight * MAX_CALL_USD
        return not self._in_flight or self.spent_usd + reserved <= self.cap_usd

    def _reserve(self) -> None:
        with self._changed:
            self._changed.wait_for(lambda: self._stopped or self.reached or self._has_room())
            if self._stopped:
                raise BudgetStoppedError("the run was stopped before this page was sent")
            if self.reached:
                raise BudgetReachedError(self.describe_stop())
            self._in_flight += 1

    def _settle(self, cost_usd: float) -> None:
        with self._changed:
            self._in_flight -= 1
            self.spent_usd += cost_usd
            self._changed.notify_all()


def budget_for(
    engine: str, cap_usd: float | None, retry_refused: bool = False
) -> OcrBudget | None:
    """The budget ``engine`` runs under; ``None`` for an engine that is free.

    Raises ``BudgetOptionError`` if a paid engine has no usable cap, or its
    model has no pinned price to meter it with.
    """
    if engine not in PAID_ENGINES:
        return None
    if cap_usd is None or not math.isfinite(cap_usd) or cap_usd <= 0:
        given = "none was given" if cap_usd is None else f"got {cap_usd}"
        raise BudgetOptionError(
            f"OCR engine {engine!r} is paid and needs a cost cap in USD above zero; {given}"
        )
    rates = _RATES.get(settings.ocr_llm_model)
    if rates is None:
        raise BudgetOptionError(
            f"no pinned price for OCR model {settings.ocr_llm_model!r}, "
            "so its spend cannot be capped"
        )
    return OcrBudget(cap_usd, rates, retry_refused)
