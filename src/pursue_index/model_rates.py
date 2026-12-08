"""Published model prices in USD per million tokens.

Anything that prices Haiku calls reads them from here, so the clean stage's
cost cap and the tranche estimate use the same figures.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelRates:
    """One model's prices, in USD per million tokens."""

    input: float
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float


# https://platform.claude.com/docs/en/about-claude/pricing, read 2026-12-08.
HAIKU_4_5 = ModelRates(
    input=1.00,
    output=5.00,
    cache_write_5m=1.25,
    cache_write_1h=2.00,
    cache_read=0.10,
)
