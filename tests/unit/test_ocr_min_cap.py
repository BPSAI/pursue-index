"""A paid OCR cap covers at least one page's first request plus its retry.

Below that, a single long page could be cut off and then refused its retry, so
the card would fail on the cap alone. The minimum is
``OCR_PAGE_WITH_RETRY_USD`` rounded up to the cent, and there is no override.
"""

from __future__ import annotations

import click
import pytest
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.ocr.budget import PAID_ENGINES, BudgetOptionError, budget_for
from pursue_index.release.rates import OCR_MIN_CAP_USD, OCR_PAGE_WITH_RETRY_USD

ONE_CENT_BELOW = round(OCR_MIN_CAP_USD - 0.01, 2)


def test_the_minimum_is_one_page_and_its_retry_rounded_up_to_the_cent() -> None:
    assert OCR_MIN_CAP_USD == 0.21
    assert OCR_MIN_CAP_USD - 0.01 < OCR_PAGE_WITH_RETRY_USD <= OCR_MIN_CAP_USD


@pytest.mark.parametrize("engine", PAID_ENGINES)
def test_a_cap_one_cent_below_the_minimum_is_refused(engine: str) -> None:
    with pytest.raises(BudgetOptionError) as refused:
        budget_for(engine, ONE_CENT_BELOW)
    assert str(refused.value) == (
        "a paid OCR cap must be at least $0.21, one page's first request plus its "
        "retry; got $0.20"
    )


def test_the_given_cap_is_not_rounded_into_the_minimum() -> None:
    with pytest.raises(BudgetOptionError, match=r"got \$0\.209$"):
        budget_for("llm", 0.209)


@pytest.mark.parametrize("engine", PAID_ENGINES)
@pytest.mark.parametrize("cap", [OCR_MIN_CAP_USD, 1_000.0])
def test_a_cap_at_or_above_the_minimum_is_accepted(engine: str, cap: float) -> None:
    budget = budget_for(engine, cap)
    assert budget is not None
    assert budget.cap_usd == cap


@pytest.mark.parametrize("engine", ["tesseract", "surya", "dots"])
@pytest.mark.parametrize("cap", [None, 0.0, ONE_CENT_BELOW])
def test_a_free_engine_needs_no_cap(engine: str, cap: float | None) -> None:
    assert budget_for(engine, cap) is None


@pytest.mark.parametrize(("command", "option"), [
    (["ocr", "run"], "--budget-usd"),
    (["ingest", "run"], "--ocr-budget-usd"),
])
def test_the_help_states_the_minimum(command: list[str], option: str) -> None:
    result = CliRunner().invoke(app, [*command, "--help"], terminal_width=200)
    assert result.exit_code == 0, result.output
    help_text = " ".join(click.unstyle(result.output).replace("│", " ").split())
    assert option in help_text
    assert "at least $0.21" in help_text
