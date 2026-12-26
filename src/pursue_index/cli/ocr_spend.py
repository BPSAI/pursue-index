"""``pursue ocr run`` under its cost cap: the check before it, the run, the report.

``pursue_index.ocr`` loads the OCR engines, so it is imported when a run starts.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import typer

from pursue_index.config.credentials import MissingAPIKeyError

if TYPE_CHECKING:
    from pursue_index.ocr.batch import OcrBatchError
    from pursue_index.ocr.budget import OcrBudget
    from pursue_index.scrape.types import Manifest


def ocr_budget_or_exit(
    engine: str | None, budget_usd: float | None, option: str = "--budget-usd",
    retry_refused: bool = False,
) -> OcrBudget | None:
    """The budget for an OCR run, or ``None`` if its engine is free. Exits 2,
    naming ``option``, if a paid engine has no cap that can be enforced or one
    below ``OCR_MIN_CAP_USD``."""
    from pursue_index.ocr.budget import BudgetOptionError, budget_for
    from pursue_index.ocr.pipeline import resolve_engine

    try:
        return budget_for(resolve_engine(engine), budget_usd, retry_refused)
    except BudgetOptionError as exc:
        typer.echo(f"{option}: {exc}", err=True)
        raise typer.Exit(code=2) from exc


def _run(m: Manifest, budget: OcrBudget | None, **options: Any) -> OcrBatchError | None:
    """Run ``ocr_all``; report and return the cards that failed, if any."""
    from pursue_index.ocr.batch import OcrBatchError
    from pursue_index.ocr.pipeline import ocr_all

    try:
        asyncio.run(ocr_all(m, budget=budget, **options))
    except MissingAPIKeyError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    except OcrBatchError as exc:
        typer.echo(str(exc), err=True)
        return exc
    finally:  # an interrupted run has spent money too
        if budget is not None:
            typer.echo(f"OCR pass summary — ${budget.spent_usd:.4f}")
    return None


def _report_spend(budget: OcrBudget, finished: int, failure: OcrBatchError | None) -> None:
    """Print the spend in the words ``pursue clean run`` uses. Exits 2 if the cap
    was reached, even by the last page."""
    from pursue_index.ocr.budget import BudgetReachedError

    outcome = "stopped" if budget.reached else "done"
    typer.echo(f"{outcome}: {finished} cards, ${budget.spent_usd:.4f} spent.")
    if budget.reached:
        # With the option, a re-run would pay for the same refused pages again.
        how = "re-run without --retry-refused" if budget.retry_refused else "re-run"
        message = f"{budget.describe_stop()}. Finished pages are cached; {how} to resume."
        typer.echo(f"BUDGET EXCEEDED: {message}", err=True)
        raise typer.Exit(code=2) from (failure or BudgetReachedError(message))


def run_ocr(m: Manifest, budget: OcrBudget | None, **options: Any) -> None:
    """OCR ``m`` under ``budget``; ``options`` go to ``ocr_all``.

    Exits 2 if the cap was reached, or 1 if a card failed or no key is set. The
    exit's cause is the ``OcrBatchError`` if any card failed, or else the
    ``BudgetReachedError``.
    """
    failure = _run(m, budget, **options)
    if budget is not None:
        pdf_cards = sum(c.asset_type == "PDF" for c in m.cards)
        _report_spend(budget, pdf_cards - len(failure.failed if failure else ()), failure)
    if failure is not None:
        raise typer.Exit(code=1) from failure
