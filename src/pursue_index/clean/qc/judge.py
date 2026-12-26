"""Anthropic vision-text judge call for the clean-quality LLM-judge layer.

Mirrors the cleaner's content-filter graceful-skip pattern. Parses
structured-output JSON returned by the judge; tolerates code-fence
wrapping and a few common malformed-response shapes by returning
``None`` rather than crashing.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pursue_index import get_logger
from pursue_index.anthropic_client import CONNECT_TIMEOUT_S, READ_TIMEOUT_S, PageClient
from pursue_index.api_billing import AttemptMeter, is_content_filter
from pursue_index.clean.qc import schema
from pursue_index.clean.qc.prompt import build_user_message, judge_system_prompt
from pursue_index.model_rates import HAIKU_4_5, SONNET_4_6, ModelRates

log = get_logger(__name__)

_client: Any = None
_MAX_TOKENS = 2048


@dataclass
class GradeResult:
    """Outcome of one judge call. ``checks`` is None when the judge
    skipped (content filter, parse failure, etc.); ``judge_skipped``
    carries the reason."""
    checks: dict[str, Any] | None
    usage: dict[str, int]
    judge_skipped: str | None
    request_id: str | None = None


def _get_client() -> Any:
    """Return a cached Anthropic client. Monkeypatched in tests."""
    global _client
    if _client is not None:
        return _client
    from pursue_index.config.credentials import anthropic_client_kwargs, build_anthropic_client

    anthropic_client_kwargs()  # refuse before the SDK can look for credentials itself
    import anthropic  # type: ignore[import-not-found]

    # No SDK retries: ``anthropic_retry`` retries, and the meter sees each attempt.
    _client = build_anthropic_client(
        anthropic.Anthropic, max_retries=0,
        timeout=anthropic.Timeout(READ_TIMEOUT_S, connect=CONNECT_TIMEOUT_S),
    )
    return _client


def _rates(model_id: str) -> ModelRates:
    """The judge's prices. A model without its own is priced as Sonnet, the default."""
    return HAIKU_4_5 if "haiku" in model_id else SONNET_4_6


def _build_request(raw_text: str, cleaned_text: str, model_id: str) -> dict[str, Any]:
    return {
        "model": model_id,
        "max_tokens": _MAX_TOKENS,
        "system": [{
            "type": "text",
            "text": judge_system_prompt(),
            "cache_control": {"type": "ephemeral"},
        }],
        "messages": [{
            "role": "user",
            "content": build_user_message(raw_text, cleaned_text),
        }],
    }


def cost_usd(usage: dict[str, int], model_id: str) -> float:
    """What a reply's usage cost. The system prompt is cached, so cache writes
    are priced at the 5-minute write rate and cache reads at the read rate."""
    rates = _rates(model_id)
    return (
        usage.get("input_tokens", 0) * rates.input
        + usage.get("output_tokens", 0) * rates.output
        + usage.get("cache_read_tokens", 0) * rates.cache_read
        + usage.get("cache_creation_tokens", 0) * rates.cache_write_5m
    ) / 1_000_000


def max_call_cost_usd(raw_text: str, cleaned_text: str, model_id: str) -> float:
    """The most one judge request can cost: a token is at least one byte, so the
    request's size bounds its input, all priced as a cache write, and
    ``max_tokens`` bounds the output."""
    request = json.dumps(_build_request(raw_text, cleaned_text, ""), ensure_ascii=False)
    sent = len(request.encode("utf-8", "surrogatepass"))
    return cost_usd(
        {"cache_creation_tokens": sent, "output_tokens": _MAX_TOKENS}, model_id
    )


_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def parse_judge_response(raw: str) -> dict | None:
    """Parse the judge's response into a dict with a `checks` key.

    Strips optional ```json ... ``` code fences. Returns None when the
    payload isn't well-formed JSON, isn't an object, or lacks `checks`.
    """
    if not raw or not raw.strip():
        return None
    body = raw.strip()
    m = _CODE_FENCE_RE.match(body)
    if m:
        body = m.group(1)
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or "checks" not in parsed:
        return None
    return parsed


def _all_not_applicable_checks() -> dict[str, dict[str, Any]]:
    """Build a fully-not_applicable checks block for skipped judge rows."""
    out: dict[str, dict[str, Any]] = {}
    for name in schema.CHECK_NAMES:
        if name == "interpretive_cleanups":
            out[name] = {"count": 0, "examples": [], "severity": "none"}
        elif name == "length_ratio":
            out[name] = {"verdict": "not_applicable", "ratio": 0.0, "severity": "none"}
        else:
            out[name] = {"verdict": "not_applicable", "evidence": "", "severity": "none"}
    return out


def build_row(
    *,
    card_id: str,
    page: int,
    raw_sha256: str,
    cleaned_sha256: str,
    judge_model_id: str,
    judge_prompt_sha256: str,
    checks: dict[str, dict[str, Any]] | None,
    judge_skipped: str | None = None,
) -> dict:
    """Compose the per-page QC sidecar entry, including the aggregate
    roll-up and provenance fields."""
    final_checks = checks if checks is not None else _all_not_applicable_checks()
    row: dict[str, Any] = {
        "card_id": card_id,
        "page": page,
        "raw_sha256": raw_sha256,
        "cleaned_sha256": cleaned_sha256,
        "judge_model_id": judge_model_id,
        "judge_prompt_sha256": judge_prompt_sha256,
        "graded_at": datetime.now(UTC).isoformat(),
        "checks": final_checks,
        "aggregate": schema.aggregate_checks(final_checks),
    }
    if judge_skipped is not None:
        row["judge_skipped"] = judge_skipped
    return row


def _classify_bad_request(exc: Exception) -> str | None:
    """Return ``content_filter`` if exc looks like Anthropic's content
    filter declining the response; None otherwise."""
    return "content_filter" if is_content_filter(exc) else None


def _extract_usage(usage: Any) -> dict[str, int]:
    """The reply's token counts; all zero when it reported none."""
    return {
        "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
        "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
        "cache_read_tokens": int(getattr(usage, "cache_read_input_tokens", 0) or 0),
        "cache_creation_tokens": int(getattr(usage, "cache_creation_input_tokens", 0) or 0),
    }


def _reply_text(content: Any) -> str:
    """The reply's text blocks joined, skipping any block that is not text."""
    return "".join(
        getattr(block, "text", "") or ""
        for block in content or ()
        if getattr(block, "type", "text") == "text"
    )


_ZERO_USAGE = {"input_tokens": 0, "output_tokens": 0,
               "cache_read_tokens": 0, "cache_creation_tokens": 0}


def grade_page(
    *, raw_text: str, cleaned_text: str, model_id: str, meter: AttemptMeter | None = None
) -> GradeResult:
    """Call the judge for one page; return parsed checks + usage.

    Requests go through the shared retry policy: throttles are waited out, and
    a request lost after it was sent is retried a bounded number of times.
    ``meter`` counts every request that failed; ``usage`` is the answer's.

    Content-filter rejections come back as ``judge_skipped='content_filter'``
    with all-not_applicable verdicts. A reply that does not parse, or carries
    no text, lands as ``judge_skipped='parse_failure'`` with its usage.
    """
    client = PageClient(_get_client())
    if meter is not None:
        client = client.through(meter)
    request = _build_request(raw_text, cleaned_text, model_id)
    try:
        response = client.messages.create(**request)
    except Exception as exc:
        reason = _classify_bad_request(exc)
        if reason is not None:
            request_id = getattr(exc, "request_id", None)
            return GradeResult(
                checks=None, usage=dict(_ZERO_USAGE),
                judge_skipped=reason, request_id=request_id,
            )
        raise
    usage = _extract_usage(getattr(response, "usage", None))
    parsed = parse_judge_response(_reply_text(response.content))
    if parsed is None or not isinstance(parsed.get("checks"), dict):
        return GradeResult(checks=None, usage=usage, judge_skipped="parse_failure")
    return GradeResult(checks=parsed["checks"], usage=usage, judge_skipped=None)
