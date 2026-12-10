"""The LLM passes of the OCR benchmark: per-page calls, usage capture, pricing.

Split out of ``run_ocr_benchmark.py`` to keep it under the arch limits. Each
page is priced at its candidate's own rates and, with a ``Budget``, refused
before its call when its worst case (first request plus a truncation retry)
could take the run past the cap.
"""

from __future__ import annotations

import time
from pathlib import Path

from _ocr_benchmark_candidates import DEFAULT_CANDIDATE, Budget, Candidate

from pursue_index.config import settings
from pursue_index.ocr import llm as ocr_llm
from pursue_index.release.rates import (
    CACHE_WRITE_MULTIPLE,
    OCR_FIRST_MAX_TOKENS,
    OCR_RETRY_MAX_TOKENS,
    WORST_CASE_IMAGE_INPUT_TOKENS,
)

# Polite pacing between LLM calls — some headroom under any observed 429s on
# the OAuth token without dragging the wall-clock too long.
LLM_CALL_DELAY_S = 1.5


def _timed(fn, img):
    """Run ``fn(img)`` returning ``(text, conf, wall_clock_s)``."""
    t0 = time.perf_counter()
    text, conf = fn(img)
    return text, conf, time.perf_counter() - t0


def _llm_cost(captured: dict, candidate: Candidate = DEFAULT_CANDIDATE) -> float:
    return (
        captured.get("input_tokens", 0) / 1_000_000 * candidate.price_input_per_m
        + captured.get("output_tokens", 0) / 1_000_000 * candidate.price_output_per_m
        + captured.get("cache_read", 0) / 1_000_000 * candidate.price_cache_read_per_m
        # Prompt-cache writes bill at 1.25x the input rate (5-minute cache).
        + captured.get("cache_creation", 0) / 1_000_000 * candidate.price_input_per_m * 1.25
    )


def _request_worst_usd(candidate: Candidate, max_tokens: int) -> float:
    """One OCR request at its worst: input at the cache-write rate, output at ``max_tokens``."""
    return (WORST_CASE_IMAGE_INPUT_TOKENS / 1_000_000 * candidate.price_input_per_m
            * CACHE_WRITE_MULTIPLE
            + max_tokens / 1_000_000 * candidate.price_output_per_m)


def page_reserve_usd(candidate: Candidate) -> float:
    """The most one page can bill at ``candidate``'s rates: its first request
    and, when that reply is cut off, its retry, both at their worst."""
    return (_request_worst_usd(candidate, OCR_FIRST_MAX_TOKENS)
            + _request_worst_usd(candidate, OCR_RETRY_MAX_TOKENS))


def _llm_one(img, candidate: Candidate = DEFAULT_CANDIDATE) -> tuple[str, float, float, dict, float]:
    """Wrap ``ocr_llm.ocr_image`` so we capture the page's token usage, summed
    over its requests (a reply cut off at its limit is asked for once more)."""
    captured: dict = {}
    original_log = ocr_llm._log_usage
    fields = {"input_tokens": "input_tokens", "output_tokens": "output_tokens",
              "cache_read": "cache_read_input_tokens",
              "cache_creation": "cache_creation_input_tokens"}

    def capture(usage, _captured=captured):
        for key, attr in fields.items():
            _captured[key] = _captured.get(key, 0) + (getattr(usage, attr, 0) or 0)
        return original_log(usage)

    ocr_llm._log_usage = capture
    try:
        text, conf, dt = _timed(ocr_llm.ocr_image, img)
    except Exception as exc:
        # The response's usage is logged before it is parsed, so a call that
        # failed after billing carries its real cost for the budget.
        if captured:
            exc.benchmark_cost_usd = _llm_cost(captured, candidate)  # type: ignore[attr-defined]
        raise
    finally:
        ocr_llm._log_usage = original_log

    if not captured:
        return text, conf, dt, {"cache_hit": True, "input_tokens": 0, "output_tokens": 0,
                                "cache_read": 0, "cache_creation": 0}, 0.0
    return text, conf, dt, {**captured, "cache_hit": False}, _llm_cost(captured, candidate)


def run_llm(images, candidate: Candidate = DEFAULT_CANDIDATE, budget: Budget | None = None):
    """OCR each page with ``candidate``'s model, priced at ``candidate``'s rates.

    With a ``budget``, each page is refused (``CapReachedError``) before its call
    when its worst case, a truncation retry included (``page_reserve_usd``),
    could take the run past the cap. A call that raises is charged its real
    cost if its response was billed, else the larger of that worst case and
    the costliest call so far.
    """
    budget = budget if budget is not None else Budget()
    rows = []
    for idx, img in enumerate(images, start=1):
        estimate = page_reserve_usd(candidate)
        budget.reserve(estimate)
        if idx > 1:
            time.sleep(LLM_CALL_DELAY_S)
        try:
            text, conf, dt, tokens, cost = _llm_one(img, candidate)
        except Exception as exc:
            # Charge the real cost when the call was billed before it failed;
            # otherwise the most it could plausibly have cost.
            billed = getattr(exc, "benchmark_cost_usd", None)
            budget.add(billed if billed is not None else max(estimate, budget.max_call_usd))
            raise
        budget.add(cost)
        rows.append({"page": idx, "text": text, "confidence": conf,
                     "wall_clock_s": dt, "cost_usd": cost, "tokens": tokens})
    return rows


def run_llm_candidate(images, candidate: Candidate, cache_root: Path | None = None,
                      budget: Budget | None = None) -> list[dict]:
    """Run ``run_llm`` under a different model, in its own cache namespace.

    ``ocr_llm``'s cache key has no model dimension, so a different
    candidate gets its own subdirectory under ``cache_root`` (default
    ``settings.ocr_dir``) rather than replaying the truth proxy's cache.
    """
    root = cache_root if cache_root is not None else settings.ocr_dir
    original_model = settings.ocr_llm_model
    original_cache_dir = ocr_llm._cache_dir
    settings.ocr_llm_model = candidate.model
    ocr_llm._cache_dir = lambda: root / ".llm-cache-benchmark" / candidate.name
    try:
        return run_llm(images, candidate, budget)
    finally:
        settings.ocr_llm_model = original_model
        ocr_llm._cache_dir = original_cache_dir
