"""Published model prices in USD per million tokens, and AssemblyAI's per hour.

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

# AssemblyAI pre-recorded transcription with speaker labels, USD per hour of
# audio. A ceiling, held above the listed price: a cap priced too low would be
# passed, one priced a little high only stops a run early. It was not re-read
# from the pricing page when pinned (2026-12-08); check it there before a paid run.
ASSEMBLYAI_USD_PER_AUDIO_HOUR = 1.00
ASSEMBLYAI_RATE_SOURCE = (
    "https://www.assemblyai.com/pricing - ceiling above the listed per-hour price; "
    "not re-read when pinned on 2026-12-08"
)
