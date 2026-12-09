"""Per-card cleanup runner.

Reads ``pages.jsonl``, cleans each unseen page via the Anthropic client,
writes per-row provenance to ``pages_cleaned.jsonl``, and respects a hard
USD budget cap that aborts mid-card if exceeded. ``page_loop`` decides how many
pages are in flight; this module decides what happens to each one.

Idempotency contract: a sidecar row whose ``input_sha256`` matches the
new input's hash is skipped. Switching model or prompt invalidates the
skip (the runner re-keys via ``idempotency_key``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pursue_index import get_logger
from pursue_index.api_billing import AttemptMeter, answer_cost_usd
from pursue_index.clean import sidecar as clean_sidecar
from pursue_index.clean.client import (
    ContentFilteredError,
    Usage,
    clean_page,
    estimate_cost_usd,
    max_page_cost_usd,
)
from pursue_index.clean.page_loop import PageInput, PageLoop, PageOutcome
from pursue_index.clean.prompt import (
    input_sha256,
    prompt_sha256,
)

log = get_logger(__name__)


# Length-divergence guard: cleaned output outside [0.2x, 2.0x] of the raw
# input is implausible for "fix OCR errors only" — refusal / preamble
# leak / silent drop. Fall back to raw.
_LENGTH_RATIO_MIN = 0.2
_LENGTH_RATIO_MAX = 2.0


class BudgetExceededError(RuntimeError):
    """Raised when the cumulative cost crosses the configured cap.

    The runner raises mid-card so partial work is preserved (the sidecar
    is appended row-by-row, so the next ``run_card`` call resumes cleanly
    via the idempotency check).

    Carries ``partial_cost_usd`` (the spend on the in-progress card
    before the cap tripped), ``card_id``, and ``pages_cleaned`` so the
    CLI can fold the partial spend into the printed summary. Without
    these, the summary under-reports total spend by the partial-card
    amount and the operator may overspend on the next invocation.
    """

    def __init__(
        self,
        message: str,
        *,
        partial_cost_usd: float = 0.0,
        card_id: str = "",
        pages_cleaned: int = 0,
    ) -> None:
        super().__init__(message)
        self.partial_cost_usd = partial_cost_usd
        self.card_id = card_id
        self.pages_cleaned = pages_cleaned


class CleanPageError(RuntimeError):
    """A page failed, so the card stopped. Carries what the card spent, the
    failed requests included, as ``BudgetExceededError`` does."""

    def __init__(
        self, message: str, *, partial_cost_usd: float, card_id: str, pages_cleaned: int
    ) -> None:
        super().__init__(message)
        self.partial_cost_usd = partial_cost_usd
        self.card_id = card_id
        self.pages_cleaned = pages_cleaned


@dataclass
class CardReport:
    """Per-card outcome stats — fed to the pilot run summary."""

    card_id: str
    pages_cleaned: int
    pages_skipped: int
    cost_usd: float
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int


def _length_diverges(raw_text: str, cleaned_text: str) -> bool:
    """True when the cleaned-output length is implausibly off the raw."""
    ratio = len(cleaned_text) / max(len(raw_text), 1)
    return ratio < _LENGTH_RATIO_MIN or ratio > _LENGTH_RATIO_MAX


def _call_cost(usage: Usage) -> float:
    """``estimate_cost_usd`` over a ``Usage``."""
    return estimate_cost_usd(
        input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_creation_tokens=usage.cache_creation_tokens,
    )


@dataclass(frozen=True)
class _CardCleaner:
    """Turns one page into its sidecar row. Runs on the page threads, so it
    keeps no state between pages and writes nothing."""

    card_id: str
    model_id: str
    prompt_sha: str

    def needs_row(self, page: int, raw_text: str, existing: dict[int, dict]) -> bool:
        """False when the sidecar already holds this input, model and prompt."""
        prior = existing.get(page)
        return prior is None or not clean_sidecar.should_skip(
            prior, input_sha256(raw_text),
            new_model_id=self.model_id, new_prompt_sha=self.prompt_sha,
        )

    def _row(self, item: PageInput, cleaned_text: str, skipped: str | None) -> dict:
        return clean_sidecar.row_from_clean(
            card_id=self.card_id, page=item.page, cleaned_text=cleaned_text,
            raw_text=item.raw_text, model_id=self.model_id, prompt_sha=self.prompt_sha,
            cleanup_skipped=skipped,
        )

    def process(self, item: PageInput) -> PageOutcome:
        """Clean one page, or record why it was skipped.

        Catches ``ContentFilteredError`` so a single rejected page does not
        crash the whole pilot mid-card (the bug that took down card
        ``7d58f0cac741650a`` page 88). The block counts at the page's worst
        case: the model ran before the filter stopped its output, and the
        block is treated as billed until a real bill shows it is free.

        Any other failure is returned in the outcome with what the page's
        requests cost, for ``PageLoop`` to count before it stops the run.
        """
        # Empty raw OCR is empty-in/empty-out — skip the model call
        # and record a clean-flagged row for provenance. Calling the model on
        # an empty payload would trip the length-divergence guard with
        # misleading provenance ("length_divergence" reads like a refusal).
        if not item.raw_text.strip():
            return PageOutcome(self._row(item, "", "empty_input"), cleaned=False)
        meter = AttemptMeter(item.max_cost_usd)
        try:
            cleaned_text, usage = clean_page(
                raw_text=item.raw_text, model_id=self.model_id, meter=meter
            )
        except ContentFilteredError as exc:
            # Bind request_id at the runner site so the per-card-page
            # correlation (card_id, page) ↔ Anthropic request_id lives in a
            # single log scope. The client already emits
            # ``clean.llm.content_filtered`` at the SDK boundary; this
            # runner-site warning gives operator post-mortems all the
            # context they need without having to join across log streams.
            log.warning(
                "clean.page.content_filtered",
                card_id=self.card_id, page=item.page,
                request_id=exc.request_id,
            )
            return PageOutcome(
                self._row(item, "", "content_filter"), cleaned=False, cost_usd=meter.failed_usd
            )
        except Exception as exc:  # noqa: BLE001 - counted here, raised by run_card
            return PageOutcome({}, cleaned=False, cost_usd=meter.failed_usd, error=exc)
        # The answer is paid for from here on, whatever fails next.
        cost_usd = meter.failed_usd + answer_cost_usd(_call_cost(usage), item.max_cost_usd)
        try:
            return self._finish(item, cleaned_text, usage, cost_usd)
        except Exception as exc:  # noqa: BLE001 - counted here, raised by run_card
            return PageOutcome({}, cleaned=False, cost_usd=cost_usd, error=exc)

    def _finish(
        self, item: PageInput, cleaned_text: str, usage: Usage, cost_usd: float
    ) -> PageOutcome:
        skipped: str | None = None
        if _length_diverges(item.raw_text, cleaned_text):
            log.warning(
                "clean.page.length_divergence",
                card_id=self.card_id, page=item.page,
                raw_len=len(item.raw_text), cleaned_len=len(cleaned_text),
                ratio=round(len(cleaned_text) / max(len(item.raw_text), 1), 3),
            )
            cleaned_text = item.raw_text
            skipped = "length_divergence"
        return PageOutcome(
            self._row(item, cleaned_text, skipped),
            cleaned=True, usage=usage, cost_usd=cost_usd,
        )


def _page_input(row: dict) -> PageInput:
    raw_text = str(row.get("text", ""))
    return PageInput(
        page=int(row.get("page", 0)),
        raw_text=raw_text,
        max_cost_usd=max_page_cost_usd(raw_text) if raw_text.strip() else 0.0,
    )


def _check_budget(loop: PageLoop, report: CardReport) -> None:
    """Raise with the card's partial spend if the run passed the cap."""
    if loop.over_budget_page is None:
        return
    raise BudgetExceededError(
        f"Cost cap ${loop.budget_usd:.2f} exceeded after page {loop.over_budget_page} "
        f"of card {report.card_id} (running ${loop.spent_usd:.4f}). Sidecar "
        f"preserved; re-run to resume.",
        partial_cost_usd=report.cost_usd,
        card_id=report.card_id,
        pages_cleaned=report.pages_cleaned,
    )


def run_card(
    *,
    card_id: str,
    pages_path: Path,
    sidecar_path: Path,
    model_id: str,
    budget_usd: float,
    running_cost_usd: float,
    page_concurrency: int = 1,
) -> CardReport:
    """Clean every uncached page in ``pages_path`` to ``sidecar_path``.

    Up to ``page_concurrency`` pages are in flight at once, and each row is
    written as soon as its page finishes, in that order. Raises ``BudgetExceededError`` if the running total
    (passed in plus this run's accumulated cost) crosses ``budget_usd``.
    """
    pages = [_page_input(row) for row in clean_sidecar.read_pages(pages_path)]
    existing = clean_sidecar.load_existing(sidecar_path)
    cleaner = _CardCleaner(card_id, model_id, prompt_sha256())
    todo = [p for p in pages if cleaner.needs_row(p.page, p.raw_text, existing)]
    report = CardReport(card_id, 0, len(pages) - len(todo), 0.0, 0, 0, 0)

    def save(outcome: PageOutcome) -> None:
        clean_sidecar.write_row(sidecar_path, outcome.row)
        report.pages_cleaned += outcome.cleaned
        report.pages_skipped += not outcome.cleaned
        report.cost_usd += outcome.cost_usd
        report.input_tokens += outcome.usage.input_tokens
        report.output_tokens += outcome.usage.output_tokens
        report.cache_read_tokens += outcome.usage.cache_read_tokens
        if outcome.row.get("cleanup_skipped") != "empty_input":
            log.info("clean.page.done", card_id=card_id, page=outcome.row["page"],
                     running_cost_usd=round(running_cost_usd + report.cost_usd, 4))

    loop = PageLoop(
        work=cleaner.process, save=save, limit=page_concurrency,
        budget_usd=budget_usd, spent_usd=running_cost_usd,
    )
    try:
        loop.run(todo)
    except Exception as exc:
        raise CleanPageError(
            f"card {card_id} stopped: {exc}",
            partial_cost_usd=loop.spent_usd - running_cost_usd,
            card_id=card_id, pages_cleaned=report.pages_cleaned,
        ) from exc
    finally:
        # The loop's total also holds the pages that failed, which save() never sees.
        report.cost_usd = loop.spent_usd - running_cost_usd
    _check_budget(loop, report)
    return report
