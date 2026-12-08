"""Published model prices in USD per million tokens.

The clean and OCR cost caps and the tranche estimate all read them from here,
so they use the same figures.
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
# Input and output as ``release.rates`` already had them; the cache prices are
# the standard multiples of input (1.25x, 2x, 0.1x), which Haiku's also follow.
SONNET_4_6 = ModelRates(
    input=3.00,
    output=15.00,
    cache_write_5m=3.75,
    cache_write_1h=6.00,
    cache_read=0.30,
)
