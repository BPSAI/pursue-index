"""The embed run's cost cap, checked against the tokens each batch was billed for.

The pipeline checks a chars/4 estimate before the run starts. While it runs,
each batch adds the ``total_tokens`` the embedder reports (one token per byte
sent if it reports none), and no batch is bought once that spend has reached
the cap, or when the batch's own worst case would pass it.
"""

from __future__ import annotations

from dataclasses import dataclass

from pursue_index.api_billing import require_cap
from pursue_index.embed.store import EmbedSummary, PageRow


class EmbedCapReachedError(RuntimeError):
    """The tokens billed so far reached the cap, so no more batches were bought.

    Every batch paid for is saved; ``summary`` says what the run did and spent.
    """

    def __init__(self, message: str, summary: EmbedSummary) -> None:
        super().__init__(message)
        self.summary = summary


def worst_case_tokens(batch: list[PageRow]) -> int:
    """At most one token per byte sent."""
    return sum(len(r.text.encode("utf-8", "surrogatepass")) for r in batch)


@dataclass(frozen=True)
class EmbedCap:
    """The run's cap in USD and its rate in USD per million tokens."""

    usd: float
    usd_per_million_tokens: float

    def __post_init__(self) -> None:
        require_cap(self.usd, "the embed cap")
        # A NaN rate prices every batch at NaN and a zero one at 0, so the cap
        # would never stop the run.
        require_cap(self.usd_per_million_tokens, "the embed rate per million tokens")

    def cost_usd(self, tokens: int) -> float:
        return tokens / 1_000_000.0 * self.usd_per_million_tokens

    def check(self, summary: EmbedSummary, next_batch: list[PageRow]) -> None:
        """Before buying ``next_batch``: raise if the spend has reached the cap,
        or the batch's worst case would pass it."""
        upcoming = self.cost_usd(worst_case_tokens(next_batch))
        if summary.spent_usd >= self.usd or summary.spent_usd + upcoming > self.usd:
            raise EmbedCapReachedError(
                f"Embed run stopped: ${summary.spent_usd:.4f} billed so far "
                f"(cap ${self.usd:.2f}). Every batch paid for is saved; "
                "re-run with what is left of the allowance to continue.",
                summary,
            )

    def charge(self, summary: EmbedSummary, batch: list[PageRow], billed_tokens: int) -> None:
        """Add a bought batch: its reported tokens, or its worst case if none."""
        summary.spent_usd += self.cost_usd(billed_tokens or worst_case_tokens(batch))
