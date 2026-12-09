"""Per-card QC runner: iterate cleaned-but-not-judged pages, write
verdicts to the QC sidecar, respect a USD budget cap.

Pure orchestration. The judge call is injected as ``grade_fn`` for
tests; production wires ``judge.grade_page``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.api_billing import AttemptMeter, answer_cost_usd
from pursue_index.clean.page_loop import MAX_BILLED_ATTEMPTS
from pursue_index.clean.qc import judge as judge_mod
from pursue_index.clean.qc import sidecar as qc_sidecar
from pursue_index.clean.qc.prompt import judge_prompt_sha256

log = get_logger(__name__)


class QcPageError(RuntimeError):
    """A page's judge request failed, so the run stopped. Carries what the card
    spent, the failed requests included."""

    def __init__(
        self, message: str, *, partial_cost_usd: float, card_id: str, pages_graded: int
    ) -> None:
        super().__init__(message)
        self.partial_cost_usd = partial_cost_usd
        self.card_id = card_id
        self.pages_graded = pages_graded


class QcBudgetExceededError(RuntimeError):
    """Raised before a page whose worst case would carry the spend past the cap."""

    def __init__(
        self, message: str, *, partial_cost_usd: float = 0.0,
        card_id: str = "", pages_graded: int = 0,
    ) -> None:
        super().__init__(message)
        self.partial_cost_usd = partial_cost_usd
        self.card_id = card_id
        self.pages_graded = pages_graded


@dataclass
class CardQcReport:
    """Per-card outcome of a QC run."""
    card_id: str
    pages_graded: int
    pages_skipped: int          # already-graded, idempotency hit
    pages_skipped_judge: int    # judge declined (content filter, parse failure)
    cost_usd: float
    input_tokens: int
    output_tokens: int


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open() as fh:
        for line in fh:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rows.append(json.loads(stripped))
            except json.JSONDecodeError:
                continue
    return rows


def _build_raw_by_page(rows: list[dict[str, Any]]) -> dict[int, str]:
    return {int(r["page"]): r.get("text", "") for r in rows if "page" in r}


def _write_verdict(
    *, card_id: str, page: int, cleaned_row: dict[str, Any], result: judge_mod.GradeResult,
    judge_model_id: str, judge_prompt_sha: str, qc_path: Path,
) -> tuple[int, int]:
    """Write one page's QC row; return (graded_delta, skipped_judge_delta)."""
    row = judge_mod.build_row(
        card_id=card_id, page=page,
        raw_sha256=cleaned_row.get("input_sha256", ""),
        cleaned_sha256=cleaned_row.get("output_sha256", ""),
        judge_model_id=judge_model_id,
        judge_prompt_sha256=judge_prompt_sha,
        checks=result.checks,
        judge_skipped=result.judge_skipped,
    )
    qc_sidecar.write_row(qc_path, row)
    skipped_judge = 1 if result.judge_skipped is not None else 0
    graded = 0 if skipped_judge else 1
    return graded, skipped_judge


@dataclass
class _LoopState:
    pages_graded: int = 0
    pages_skipped: int = 0
    pages_skipped_judge: int = 0
    cost_usd: float = 0.0


def _page_cost(
    result: judge_mod.GradeResult, meter: AttemptMeter, model_id: str
) -> float:
    """The failed requests, and the answer at its usage or, with none, its worst
    case. A content-filter block has no answer: the meter counted it."""
    if result.judge_skipped == "content_filter":
        return meter.failed_usd
    priced = judge_mod.cost_usd(result.usage, model_id)
    return meter.failed_usd + answer_cost_usd(priced, meter.worst_usd)


def _require_room(
    state: _LoopState, worst_usd: float, budget_usd: float, card_id: str, page: int
) -> None:
    """Raise unless the page's every billed attempt still fits under the cap."""
    reserve_usd = worst_usd * MAX_BILLED_ATTEMPTS
    if state.cost_usd + reserve_usd > budget_usd:
        raise QcBudgetExceededError(
            f"${state.cost_usd:.4f} spent, and {card_id} page {page} could cost "
            f"${reserve_usd:.4f} more, past the ${budget_usd:.2f} cap; not sent",
            partial_cost_usd=state.cost_usd, card_id=card_id,
            pages_graded=state.pages_graded,
        )


def _page_error(
    exc: Exception, state: _LoopState, card_id: str, page: int, spent_usd: float
) -> QcPageError:
    return QcPageError(
        f"{card_id} page {page}: {exc}", partial_cost_usd=spent_usd,
        card_id=card_id, pages_graded=state.pages_graded,
    )


def _step_one_row(
    *, cleaned_row: dict[str, Any], state: _LoopState, totals: dict[str, int],
    existing_qc: dict[int, dict[str, Any]], raw_by_page: dict[int, str],
    judge_model_id: str, judge_prompt_sha: str, card_id: str,
    qc_path: Path, budget_usd: float,
    grade_fn: Callable[..., judge_mod.GradeResult],
) -> None:
    """Process one cleaned-row: idempotency check, budget gate, grade, accumulate.
    Raises QcBudgetExceededError when the cap would be crossed."""
    page = int(cleaned_row.get("page", 0))
    raw_sha = cleaned_row.get("input_sha256", "")
    cleaned_sha = cleaned_row.get("output_sha256", "")
    existing = existing_qc.get(page, {})
    if existing and qc_sidecar.should_skip_qc(
        existing, raw_sha256=raw_sha, cleaned_sha256=cleaned_sha,
        judge_model_id=judge_model_id, judge_prompt_sha256=judge_prompt_sha,
    ):
        state.pages_skipped += 1
        return
    raw_text = raw_by_page.get(page, "")
    meter = AttemptMeter(judge_mod.max_call_cost_usd(
        raw_text, cleaned_row.get("text_cleaned", ""), judge_model_id
    ))
    _require_room(state, meter.worst_usd, budget_usd, card_id, page)
    try:
        result = grade_fn(
            raw_text=raw_text, cleaned_text=cleaned_row.get("text_cleaned", ""),
            model_id=judge_model_id, meter=meter,
        )
    except Exception as exc:
        raise _page_error(exc, state, card_id, page, state.cost_usd + meter.failed_usd) from exc
    # The answer is paid for from here on, whatever fails next.
    state.cost_usd += _page_cost(result, meter, judge_model_id)
    try:
        graded_delta, skipped_judge_delta = _write_verdict(
            card_id=card_id, page=page, cleaned_row=cleaned_row, result=result,
            judge_model_id=judge_model_id, judge_prompt_sha=judge_prompt_sha,
            qc_path=qc_path,
        )
    except Exception as exc:
        raise _page_error(exc, state, card_id, page, state.cost_usd) from exc
    state.pages_graded += graded_delta
    state.pages_skipped_judge += skipped_judge_delta
    for k, v in result.usage.items():
        totals[k] = totals.get(k, 0) + v


def run_card(
    *,
    card_id: str,
    raw_path: Path,
    cleaned_path: Path,
    qc_path: Path,
    judge_model_id: str,
    budget_usd: float,
    judge_prompt_sha: str | None = None,
    grade_fn: Callable[..., judge_mod.GradeResult] | None = None,
) -> CardQcReport:
    """Grade every cleaned page not yet in the QC sidecar.

    ``grade_fn`` defaults to ``judge.grade_page``; tests inject a fake.
    A page is sent only if the spend so far plus its worst case, every
    attempt the retry policy may send included, fits under ``budget_usd``;
    otherwise ``QcBudgetExceededError`` is raised and nothing more is spent.
    """
    if grade_fn is None:
        grade_fn = judge_mod.grade_page
    if judge_prompt_sha is None:
        judge_prompt_sha = judge_prompt_sha256()

    raw_by_page = _build_raw_by_page(_load_jsonl(raw_path))
    cleaned_rows = _load_jsonl(cleaned_path)
    existing_qc = qc_sidecar.load_existing(qc_path)

    state = _LoopState()
    totals = {"input_tokens": 0, "output_tokens": 0,
              "cache_read_tokens": 0, "cache_creation_tokens": 0}
    for cleaned_row in cleaned_rows:
        _step_one_row(
            cleaned_row=cleaned_row, state=state, totals=totals,
            existing_qc=existing_qc, raw_by_page=raw_by_page,
            judge_model_id=judge_model_id, judge_prompt_sha=judge_prompt_sha,
            card_id=card_id, qc_path=qc_path, budget_usd=budget_usd,
            grade_fn=grade_fn,
        )
    return CardQcReport(
        card_id=card_id,
        pages_graded=state.pages_graded,
        pages_skipped=state.pages_skipped,
        pages_skipped_judge=state.pages_skipped_judge,
        cost_usd=state.cost_usd,
        input_tokens=totals["input_tokens"],
        output_tokens=totals["output_tokens"],
    )
