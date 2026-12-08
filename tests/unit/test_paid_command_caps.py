"""Every paid ``pursue`` command refuses a spending cap that would not cap anything.

``inf`` and ``nan`` never compare as exceeded, so either one switches a cap off.
A cap of 0 or less allows no spend. All are refused before any work starts.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import click
import pytest
from click.testing import Result
from typer.main import get_command
from typer.testing import CliRunner

from pursue_index.clean.qc import runner as qc_runner
from pursue_index.clean.runner import CardReport
from pursue_index.cli import clean_cli
from pursue_index.cli.commands import app
from pursue_index.config import settings
from tests.support.ingest_corpus import staged_corpus
from tests.unit import test_clean_qc_cli, test_embed_cli, test_vision_cli

Paid = Callable[[str], tuple[Result, list]]


def _clean_inputs(tmp_path: Path) -> Path:
    """A one-card manifest with the OCR files the clean and QC passes look for."""
    manifest = tmp_path / "m.json"
    test_clean_qc_cli._write_manifest(manifest, ["aaaa"])
    card = tmp_path / "ocr" / "aaaa"
    card.mkdir(parents=True)
    (card / "pages.jsonl").write_text("")
    (card / "pages_cleaned.jsonl").write_text("")
    return manifest


def _vision(tmp_path: Path, monkeypatch) -> Paid:
    calls: list = []

    def examine(item, **_kw) -> dict:
        calls.append(item)
        return test_vision_cli._examination(item)

    test_vision_cli._patch_seams(monkeypatch, examine)
    manifest = tmp_path / "m.json"
    test_vision_cli._write_manifest(manifest, [test_vision_cli._img_card("imgA")])
    args = ["vision", "run", "--manifest", str(manifest), "--out", str(tmp_path / "o"),
            "--live", "--confirm-live", "--budget-usd"]
    return lambda cap: (CliRunner().invoke(app, [*args, cap]), calls)


def _clean(tmp_path: Path, monkeypatch) -> Paid:
    calls: list = []

    def run_card(**kw) -> CardReport:
        calls.append(kw)
        return CardReport(kw["card_id"], 1, 0, 0.01, 0, 0, 0)

    monkeypatch.setattr(clean_cli, "run_card", run_card)
    args = ["clean", "run", "--manifest", str(_clean_inputs(tmp_path)), "--budget-usd"]
    return lambda cap: (CliRunner().invoke(app, [*args, cap]), calls)


def _clean_qc(tmp_path: Path, monkeypatch) -> Paid:
    calls: list = []

    def run_card(**kw) -> qc_runner.CardQcReport:
        calls.append(kw)
        return qc_runner.CardQcReport(
            card_id=kw["card_id"], pages_graded=1, pages_skipped=0, pages_skipped_judge=0,
            cost_usd=0.01, input_tokens=0, output_tokens=0,
        )

    monkeypatch.setattr(qc_runner, "run_card", run_card)
    args = ["clean", "qc", "run", "--manifest", str(_clean_inputs(tmp_path)), "--budget-usd"]
    return lambda cap: (CliRunner().invoke(app, [*args, cap]), calls)


def _embed(tmp_path: Path, monkeypatch) -> Paid:
    captured: dict = {}
    test_embed_cli._patch_pipeline_and_adapter(monkeypatch, captured)
    args = ["embed", "run", "--manifest", str(test_embed_cli._stub_manifest(tmp_path)),
            "--image-observations-index", str(tmp_path / "none.json"), "--cost-cap-usd"]
    return lambda cap: (CliRunner().invoke(app, [*args, cap]), list(captured))


def _ingest(tmp_path: Path, monkeypatch) -> Paid:
    corpus = staged_corpus(tmp_path, monkeypatch)
    corpus.broken.clear()

    def run(cap: str) -> tuple[Result, list]:
        result = corpus.run("--cost-cap-usd", cap)
        return result, [*corpus.ocr_calls, *corpus.embedder.texts]

    return run


PAID = {
    "vision run --budget-usd": _vision,
    "clean run --budget-usd": _clean,
    "clean qc run --budget-usd": _clean_qc,
    "embed run --cost-cap-usd": _embed,
    "ingest run --cost-cap-usd": _ingest,
}


@pytest.fixture(params=PAID)
def paid(request, tmp_path: Path, monkeypatch) -> tuple[str, Paid]:
    """One paid command's option name, and how to run it with a given cap."""
    monkeypatch.setattr(settings, "data_root", tmp_path)
    return request.param.split()[-1], PAID[request.param](tmp_path, monkeypatch)


@pytest.mark.parametrize("cap", ["inf", "-inf", "nan", "0", "-1"])
def test_an_unusable_cap_is_refused_before_any_paid_call(paid, cap: str) -> None:
    option, run = paid
    result, calls = run(cap)
    assert calls == []
    assert result.exit_code == 2, result.output
    assert option in click.unstyle(result.output)


def test_a_usable_cap_is_accepted(paid) -> None:
    _option, run = paid
    result, calls = run("5")
    assert result.exit_code == 0, result.output
    assert calls


def _cap_options(command: click.Command, path: str = "") -> set[str]:
    """``"<command path> <option>"`` for every dollar cap under ``command``."""
    if (subcommands := getattr(command, "commands", None)) is not None:
        return {
            found for name, sub in subcommands.items()
            for found in _cap_options(sub, f"{path} {name}".strip())
        }
    return {
        f"{path} {opt}" for param in command.params for opt in param.opts
        if opt.startswith("--") and opt.endswith("-usd")
    }


def test_every_dollar_cap_in_the_cli_is_covered_here() -> None:
    """A new paid command has to be added above. OCR's cap has its own tests."""
    found = _cap_options(get_command(app))
    assert {f for f in found if not f.startswith("ocr ")} == set(PAID)
