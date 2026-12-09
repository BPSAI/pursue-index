"""The cost cap for AssemblyAI transcription, metered by audio duration.

AssemblyAI bills by the hour of audio. A file's cost is its duration at the
pinned rate (``model_rates``), counted once per channel when it is sent as
``multichannel``, in case each channel is billed. A file is sent only if that
cost still fits under the cap. A transcription that fails after the upload may
have been billed, so it counts at the file's full duration; one that succeeds
counts at the duration AssemblyAI reports.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pursue_index.api_billing import require_cap
from pursue_index.model_rates import ASSEMBLYAI_RATE_SOURCE, ASSEMBLYAI_USD_PER_AUDIO_HOUR
from pursue_index.transcribe.eligibility import EligibleItem
from pursue_index.transcribe.errors import ApiKeyMissingError
from pursue_index.transcribe.result import TranscriptResult

USD_PER_AUDIO_HOUR = ASSEMBLYAI_USD_PER_AUDIO_HOUR
RATE_SOURCE = ASSEMBLYAI_RATE_SOURCE
_SECONDS_PER_HOUR = 3_600.0

DurationFn = Callable[[Path], float | None]


class BudgetOptionError(ValueError):
    """The paid path was asked for without a cap that can be enforced."""


@dataclass
class TranscribeBudget:
    """Spend against a cap, one file at a time."""

    cap_usd: float
    spent_usd: float = 0.0

    def __post_init__(self) -> None:
        require_cap(self.cap_usd, "the transcription cap")

    @staticmethod
    def cost_usd(duration_s: float, multichannel: bool) -> float:
        channels = 2 if multichannel else 1
        return duration_s / _SECONDS_PER_HOUR * USD_PER_AUDIO_HOUR * channels

    def fits(self, cost_usd: float) -> bool:
        return self.spent_usd + cost_usd <= self.cap_usd

    def charge(self, cost_usd: float) -> None:
        self.spent_usd += cost_usd


class CapReachedError(Exception):
    """The next file's cost would pass the cap, so it was not sent."""


class UnpricedError(Exception):
    """The file's duration is unknown, so the cap cannot price it; not sent."""


@dataclass(frozen=True)
class MeteredSend:
    """Sends a file under ``budget``, pricing it by ``duration_fn`` first."""

    budget: TranscribeBudget
    duration_fn: DurationFn

    def _price(self, item: EligibleItem, path: Path, multichannel: bool) -> float:
        """The file's cost at its full duration, if it fits under the cap."""
        duration = self.duration_fn(path)
        if duration is None:
            raise UnpricedError(
                f"audio duration unknown for {path}; not sent, as the cap cannot price it"
            )
        cost = self.budget.cost_usd(duration, multichannel)
        if not self.budget.fits(cost):
            raise CapReachedError(
                f"{item.card_id}{f' [{item.row_key}]' if item.row_key else ''} would cost "
                f"${cost:.4f}, and ${self.budget.spent_usd:.4f} of the "
                f"${self.budget.cap_usd:.2f} cap is spent; it and the rows after it were not sent"
            )
        return cost

    def send(
        self, item: EligibleItem, path: Path, multichannel: bool,
        transcribe_fn: Callable[..., TranscriptResult],
    ) -> TranscriptResult:
        """``transcribe_fn`` under the cap. A failure after the file may have
        been sent counts at its full duration; an answer counts at the duration
        AssemblyAI reports, or the full one if it reports none."""
        worst_usd = self._price(item, path, multichannel)
        try:
            result = transcribe_fn(path, multichannel=multichannel)
        except ApiKeyMissingError:
            raise  # refused before anything was sent
        except Exception:
            self.budget.charge(worst_usd)
            raise
        reported = result.audio_duration_s
        if reported is None or not reported > 0:
            self.budget.charge(worst_usd)
        else:
            self.budget.charge(self.budget.cost_usd(reported, result.multichannel))
        return result


def budget_for(cap_usd: float | None) -> TranscribeBudget:
    """A budget for ``cap_usd``. Raises ``BudgetOptionError`` unless it is a
    finite amount above zero."""
    if cap_usd is None or not math.isfinite(cap_usd) or cap_usd <= 0:
        given = "none was given" if cap_usd is None else f"got {cap_usd}"
        raise BudgetOptionError(
            f"AssemblyAI transcription is paid and needs a cost cap in USD above zero; {given}"
        )
    return TranscribeBudget(cap_usd)
