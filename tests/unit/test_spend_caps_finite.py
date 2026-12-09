"""Every spend cap refuses, when it is built, an amount it could not enforce.

A NaN cap never compares as reached, and nothing passes an infinite one, so
either would let a paid run spend without limit. Zero and negative caps admit
no request at all and are refused as mistakes.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import click
import pytest
from typer.testing import CliRunner

from pursue_index.api_billing import AttemptMeter
from pursue_index.clean.page_loop import PageInput, PageLoop, PageOutcome
from pursue_index.clean.qc import runner as qc_runner
from pursue_index.cli import clean_cli, clean_qc_cli
from pursue_index.embed.spend import EmbedCap, EmbedCapReachedError
from pursue_index.embed.store import EmbedSummary, PageRow
from pursue_index.model_rates import SONNET_4_6
from pursue_index.ocr.budget import OcrBudget
from pursue_index.transcribe.spend import TranscribeBudget
from pursue_index.vision.spend import SpendBudget

BAD_CAPS = [math.nan, math.inf, -math.inf, 0.0, -1.0]


def _page_loop(cap: float) -> PageLoop:
    return PageLoop(
        work=lambda item: PageOutcome({}, cleaned=False),
        save=lambda outcome: None, limit=1, budget_usd=cap, spent_usd=0.0,
    )


BUILDERS: dict[str, Callable[[float], Any]] = {
    "embed": lambda cap: EmbedCap(cap, 0.12),
    # A NaN rate prices every batch at NaN and a zero one at 0: neither stops.
    "embed-rate": lambda rate: EmbedCap(5.0, rate),
    "transcribe": TranscribeBudget,
    "clean": _page_loop,
    "ocr": lambda cap: OcrBudget(cap, SONNET_4_6),
    "vision": lambda cap: SpendBudget(cap, "claude-sonnet-4-6"),
    "attempt-meter": AttemptMeter,
}


@pytest.mark.parametrize("cap", BAD_CAPS, ids=repr)
@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_a_cap_that_is_not_finite_and_above_zero_is_refused(name: str, cap: float) -> None:
    with pytest.raises(ValueError, match="above zero") as caught:
        BUILDERS[name](cap)
    assert repr(cap) in str(caught.value) or str(cap) in str(caught.value)


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_a_finite_cap_above_zero_is_accepted(name: str) -> None:
    BUILDERS[name](0.5)


@pytest.mark.parametrize("cap", ["nan", "inf", "-inf", "0", "-1"])
@pytest.mark.parametrize("stage", [["run"], ["qc", "run"]], ids=["clean", "clean-qc"])
def test_the_clean_commands_refuse_such_a_cap_before_any_card(
    stage: list[str], cap: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[str] = []

    def fake_run_card(**kwargs: Any) -> None:
        calls.append(kwargs["card_id"])

    monkeypatch.setattr(clean_cli, "run_card", fake_run_card)
    monkeypatch.setattr(qc_runner, "run_card", fake_run_card)
    manifest = tmp_path / "m.json"
    manifest.write_text("{}")
    monkeypatch.setattr(clean_cli, "_resolve_cards", lambda *a, **k: ["aaaa"])
    monkeypatch.setattr(clean_qc_cli, "_resolve_cards", lambda *a, **k: ["aaaa"])
    result = CliRunner().invoke(
        clean_cli.clean_app, [*stage, "--manifest", str(manifest), "--budget-usd", cap]
    )
    assert result.exit_code == 2, result.output
    # The error box wraps at the runner's width, so join its lines first.
    text = " ".join(click.unstyle(result.output).replace("│", " ").split())
    assert "greater than 0" in text, result.output
    assert calls == []


def test_a_finite_embed_cap_still_stops_at_the_cap() -> None:
    cap = EmbedCap(1.0, 1_000_000.0)  # $1 per token
    summary = EmbedSummary()
    batch = [PageRow(card_id="c", page=1, text="a", text_sha="")]
    cap.check(summary, batch)
    cap.charge(summary, batch, billed_tokens=1)
    with pytest.raises(EmbedCapReachedError):
        cap.check(summary, batch)


def test_a_finite_clean_cap_still_stops_at_the_cap() -> None:
    saved: list[int] = []
    loop = PageLoop(
        work=lambda item: PageOutcome({"page": item.page}, cleaned=True, cost_usd=0.6),
        save=lambda outcome: saved.append(outcome.row["page"]),
        limit=1, budget_usd=1.0, spent_usd=0.0,
    )
    loop.run([PageInput(page=p, raw_text="x", max_cost_usd=0.1) for p in (1, 2, 3)])
    assert saved == [1, 2]
    assert loop.over_budget_page == 2
