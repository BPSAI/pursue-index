"""LLM-based OCR fallback (Anthropic vision).

This module provides an ``ocr_image(img) -> (text, confidence)`` seam matching
the contract used by ``ocr.pipeline.ocr_image`` (Tesseract) and
``ocr.surya.ocr_image`` (Surya), so it slots directly into ``_run_engine``
without changing orchestration.

The default provider is Anthropic; OpenAI is a stub for v1. The system prompt
is sent with ``cache_control={"type": "ephemeral"}`` so subsequent calls in
the same window pay the cache-read rate (~10x cheaper) for the static
instructions. Per-page responses are also cached on disk by image
content-hash, so re-runs of the same PDF spend zero tokens.
"""

from __future__ import annotations

import hashlib
import threading
from pathlib import Path
from typing import Any

from PIL import Image

from pursue_index import anthropic_client, get_logger
from pursue_index.api_billing import is_content_filter
from pursue_index.config import settings
from pursue_index.ocr import llm_cache
from pursue_index.ocr._llm_image import image_hash, image_to_b64
from pursue_index.ocr._llm_parsing import (
    ZERO_USAGE,
    add_usage,
    extract_usage,
    parse_response,
)
from pursue_index.ocr.budget import RETRY_CALL_USD, OcrBudget
from pursue_index.release.rates import OCR_FIRST_MAX_TOKENS, OCR_RETRY_MAX_TOKENS

log = get_logger(__name__)

_client: Any = None
_client_lock = threading.Lock()
_page_locks = llm_cache.KeyedLocks()


class ContentFilterError(Exception):
    """Anthropic's output content filter blocked the page (HTTP 400), now or in
    an earlier run.

    Distinct from other API errors so callers (the llm→dots fallback runner)
    can route just this case to the local backstop instead of failing the card.
    """


def _is_content_filter_error(exc: Exception) -> bool:
    """True if ``exc`` is Anthropic's output content filter blocking the page.

    Known by the error's body (its ``type``, or the filter's wording), not by
    an exact status, the same way the clean and judge stages and the spend
    meter recognise it (``api_billing.is_content_filter``).
    """
    return is_content_filter(exc)

_SYSTEM_PROMPT = """You are an expert OCR engine for declassified U.S. government documents \
(typewriter scans, faded carbon copies, multi-column FBI forms, hand-stamped redactions, \
marginalia, and handwritten annotations).

Transcribe every page VERBATIM:
- Preserve original line breaks, spacing, and capitalization.
- Mark a BLANK redacted region (black bar, white-out, or "REDACTED" stamp with no visible \
text) as [REDACTED]. If a redaction instead prints a FOIA exemption code in place of the \
withheld text (e.g. (b)(1), (b)(3), (b)(6), 1.4a), transcribe that code VERBATIM where it \
appears — the printed code is the redaction marker; do not add a [REDACTED] wrapper around it.
- A colored strike-through or line drawn over a still-legible classification marking \
(e.g. (SECRET//REL TO USA, FVEY), (S//RELIDO)) is a DECLASSIFICATION annotation, NOT a \
redaction. Transcribe the marking verbatim as content; do not mark it [REDACTED].
- Transcribe only what is physically visible on THIS page. If text is covered (e.g. by a \
label or sticker) or otherwise unreadable, mark it [ILLEGIBLE]. Do NOT fill it in from memory, \
from repeated boilerplate, or from outside knowledge — even if you "know" what a standard marking says.
- Mark any portion you cannot read with reasonable certainty as [ILLEGIBLE].
- Do not summarize, paraphrase, translate, or correct apparent typos.
- Do not add commentary.

Return your response as STRICT JSON with exactly two fields:
{
  "text": "<the verbatim transcription>",
  "confidence": <integer 0-100, your self-rated confidence in the transcription>
}

The "confidence" should reflect how legible the page is and how complete your transcription \
is. A clean typewritten page → 95+. A faded carbon with some illegible patches → 60-75. \
A nearly-blank or noise-only page → 0-20."""


def _get_anthropic_client() -> Any:
    """Return the cached Anthropic client, built once across page threads."""
    global _client
    with _client_lock:
        if _client is None:
            _client = anthropic_client.build_page_client()
        return _client


def _cache_dir() -> Path:
    """Where image-hash → response JSON files live."""
    return settings.ocr_dir / ".llm-cache"


def _prompt_version() -> str:
    """Short hash of the active system prompt.

    Folded into the cache key so a prompt-contract change busts the
    image-content cache — otherwise re-OCR would silently return the
    transcription produced under the OLD prompt.
    """
    return hashlib.sha256(_SYSTEM_PROMPT.encode("utf-8")).hexdigest()[:8]


def _cache_key(img: Image.Image) -> str:
    """Cache key = image content hash + prompt version (prompt-aware)."""
    return f"{image_hash(img)}-p{_prompt_version()}"


def _build_request(image_b64: str, max_tokens: int = OCR_FIRST_MAX_TOKENS) -> dict[str, Any]:
    """Anthropic ``messages.create`` kwargs for a single-page transcription.

    The system block is split out and marked ``cache_control=ephemeral`` so the
    static instruction text is billed at the cache-read rate after the first
    call in the window.
    """
    return {
        "model": settings.ocr_llm_model,
        "max_tokens": max_tokens,
        "system": [
            {
                "type": "text",
                "text": _SYSTEM_PROMPT,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": image_b64,
                        },
                    },
                    {
                        "type": "text",
                        "text": "Transcribe this page. Respond with only the JSON object.",
                    },
                ],
            }
        ],
    }


def _log_usage(usage: Any) -> None:
    """Emit a structured ``ocr.llm.usage`` event so we never silently spend."""
    log.info(
        "ocr.llm.usage",
        provider=settings.ocr_llm_provider,
        model=settings.ocr_llm_model,
        input_tokens=getattr(usage, "input_tokens", 0),
        output_tokens=getattr(usage, "output_tokens", 0),
        cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0),
        cache_creation_tokens=getattr(usage, "cache_creation_input_tokens", 0),
    )


def _ocr_image_anthropic(
    img: Image.Image, sha: str, budget: OcrBudget | None
) -> tuple[str, float, dict[str, int]]:
    """Call Anthropic vision for a single page image.

    Asked for at ``OCR_FIRST_MAX_TOKENS``; a reply cut off there is asked for
    once more at ``OCR_RETRY_MAX_TOKENS``, reserved at its own worst case, and
    that reply is used. ``BudgetReachedError`` if the cap cannot cover it.

    Returns ``(text, confidence, usage_dict)``: ``ZERO_USAGE``'s keys, summed
    over the requests sent, whichever SDK fields were populated.
    """
    client = _get_anthropic_client()
    image_b64 = image_to_b64(img)
    first = client if budget is None else client.through(budget.charge)
    response = _send(first, _build_request(image_b64), sha)
    used = extract_usage(response.usage)
    if getattr(response, "stop_reason", None) == "max_tokens":
        log.info("ocr.llm.truncated_retry", max_tokens=OCR_RETRY_MAX_TOKENS, sha=sha[:12])
        retry = client if budget is None else client.through(
            lambda send: budget.charge(send, worst_usd=RETRY_CALL_USD)
        )
        response = _send(retry, _build_request(image_b64, OCR_RETRY_MAX_TOKENS), sha)
        used = add_usage(used, extract_usage(response.usage))
    raw = response.content[0].text if response.content else ""
    text, confidence = parse_response(raw)
    return text, confidence, used


def _send(client: Any, request: dict[str, Any], sha: str) -> Any:
    """One ``messages.create``; a content-filter block raises ``ContentFilterError``."""
    log.info("ocr.llm.call", provider="anthropic", model=settings.ocr_llm_model, sha=sha[:12])
    try:
        response = client.messages.create(**request)
    except Exception as exc:
        if _is_content_filter_error(exc):
            log.warning("ocr.llm.content_filter", model=settings.ocr_llm_model, sha=sha[:12])
            raise ContentFilterError(str(exc)) from exc
        raise
    _log_usage(response.usage)
    return response


def _cache_hit(sha: str) -> tuple[str, float, dict[str, int]] | None:
    cached = llm_cache.load(_cache_dir(), sha)
    if cached is None:
        return None
    log.info("ocr.llm.cache_hit", sha=sha[:12])
    return *cached, dict(ZERO_USAGE)


def _call_provider(
    img: Image.Image, sha: str, budget: OcrBudget | None
) -> tuple[str, float, dict[str, int]]:
    provider = settings.ocr_llm_provider
    if provider == "anthropic":
        return _ocr_image_anthropic(img, sha, budget)
    if provider == "openai":
        raise NotImplementedError(
            "OpenAI provider is a v2 stub; set PURSUE_OCR_LLM_PROVIDER=anthropic for now."
        )
    raise ValueError(f"Unknown LLM provider: {provider!r}")


def ocr_image_with_usage(
    img: Image.Image, budget: OcrBudget | None = None, *, cache_only: bool = False
) -> tuple[str, float, dict[str, int]]:
    """Return ``(text, confidence, usage)`` for a single page image.

    ``usage`` is a dict with ``input_tokens`` / ``output_tokens`` /
    ``cache_read_tokens`` / ``cache_creation_tokens``. Cache hits return
    an all-zeros usage dict (no tokens spent), so a downstream tracker
    can sum without double-counting.

    An identical image already in flight is waited for and then read from the
    cache, so it is paid for once. With ``cache_only`` nothing is ever sent: a
    page that is not cached raises ``llm_cache.CacheMissError``.

    With a ``budget``, a page that is not cached waits until its request fits,
    and raises ``BudgetReachedError`` once the cap is reached.

    Raises ``ContentFilterError`` if the content filter blocks the page. That is
    cached for the page, prompt and model, and raised again without a request
    unless ``budget`` allows a retry.

    Use this variant from runs that keep their own tally
    (``scripts/reocr_altered.py``).
    Use ``ocr_image`` if you only need the text + confidence.
    """
    sha = _cache_key(img)
    hit = _cache_hit(sha)
    if hit is not None:
        return hit
    if cache_only:
        raise llm_cache.CacheMissError(sha)
    with _page_locks.hold(sha):
        hit = _cache_hit(sha)
        if hit is not None:
            return hit
        model = settings.ocr_llm_model
        if llm_cache.is_refused(_cache_dir(), sha, model) and not (budget and budget.may_retry(sha)):
            log.info("ocr.llm.refused_before", model=model, sha=sha[:12])
            raise ContentFilterError(
                "the content filter blocked this page in an earlier request, so it was not "
                "sent again (`pursue ocr run --retry-refused` sends it)"
            )
        try:
            text, confidence, usage = _call_provider(img, sha, budget)
        except ContentFilterError:
            # A refusal that cannot be saved still sends the page to dots.mocr in
            # this run; a later run will send it once more.
            unsaved = llm_cache.try_store_refusal(_cache_dir(), sha, model)
            if unsaved is not None:
                log.warning("ocr.llm.refusal_not_saved", model=model, sha=sha[:12], error=unsaved)
            raise
        llm_cache.store(_cache_dir(), sha, text, confidence)
        return text, confidence, usage


def ocr_image(img: Image.Image, budget: OcrBudget | None = None) -> tuple[str, float]:
    """Return ``(text, confidence)`` for a single page image via the LLM.

    Looks up a content-hash cache first; falls back to the configured
    provider (Anthropic by default). Delegates to ``ocr_image_with_usage``
    and drops the usage dict — call that variant directly if you need
    token tracking.
    """
    text, confidence, _ = ocr_image_with_usage(img, budget)
    return text, confidence
