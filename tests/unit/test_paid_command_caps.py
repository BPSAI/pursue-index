"""Every paid ``pursue`` command refuses a spending cap that would not cap anything.

``inf`` and ``nan`` never compare as exceeded, so either one switches a cap off.
A cap of 0 or less allows no spend. All are refused before any work starts.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from pathlib import Path

import click
import pytest
from click.testing import Result
from PIL import Image
from typer.main import get_command
from typer.testing import CliRunner

from pursue_index.clean.qc import runner as qc_runner
from pursue_index.clean.runner import CardReport
from pursue_index.cli import clean_cli
from pursue_index.cli.commands import app
from pursue_index.config import settings
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.scrape.types import CardMetadata, Manifest
from pursue_index.transcribe import client as transcribe_client
from pursue_index.transcribe import probe as transcribe_probe
from tests.support.ingest_corpus import staged_corpus
from tests.support.ocr_sdk import install_sdk
from tests.unit import (
    test_clean_qc_cli,
    test_embed_cli,
    test_reocr_spend_cap,
    test_transcribe_budget,
    test_vision_cli,
)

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


APPROVAL = "https://github.com/BPSAI/pursue-index/issues/1#issuecomment-1"


def _embed_args(tmp_path: Path) -> list[str]:
    return ["embed", "run", "--manifest", str(test_embed_cli._stub_manifest(tmp_path)),
            "--image-observations-index", str(tmp_path / "none.json")]


def _embed(tmp_path: Path, monkeypatch, option: str = "--cost-cap-usd") -> Paid:
    captured: dict = {}
    test_embed_cli._patch_pipeline_and_adapter(monkeypatch, captured)
    args = [*_embed_args(tmp_path), "--approval", APPROVAL]
    if option != "--cost-cap-usd":
        args += ["--cost-cap-usd", "1"]
    args.append(option)
    return lambda cap: (CliRunner().invoke(app, [*args, cap]), list(captured))


def _embed_rate(tmp_path: Path, monkeypatch) -> Paid:
    """Not a cap, but the cost estimate held against the cap is made with it."""
    return _embed(tmp_path, monkeypatch, "--usd-per-million-tokens")


def _ingest_run(tmp_path: Path, monkeypatch, option: str, ocr_budget_usd: float | None) -> Paid:
    """``staged_corpus`` sets the data root itself."""
    corpus = staged_corpus(tmp_path, monkeypatch)
    corpus.broken.clear()

    def run(cap: str) -> tuple[Result, list]:
        result = corpus.run(option, cap, ocr_budget_usd=ocr_budget_usd)
        return result, [*corpus.ocr_calls, *corpus.embedder.texts]

    return run


def _ingest(tmp_path: Path, monkeypatch) -> Paid:
    return _ingest_run(tmp_path, monkeypatch, "--cost-cap-usd", 5.0)


def _ingest_ocr(tmp_path: Path, monkeypatch) -> Paid:
    return _ingest_run(tmp_path, monkeypatch, "--ocr-budget-usd", None)


def _ocr(tmp_path: Path, monkeypatch) -> Paid:
    """One card, OCR'd by the paid ``llm`` engine down to a fake SDK client."""
    monkeypatch.setattr(settings, "data_root", tmp_path)
    sdk = install_sdk(monkeypatch)
    monkeypatch.setattr(ocr_pipeline, "asset_path_for", lambda c: tmp_path / f"{c.card_id}.pdf")
    monkeypatch.setattr(ocr_pooled, "page_count", lambda _path: 1)
    monkeypatch.setattr(ocr_pooled, "render_page", lambda *_a: Image.new("RGB", (1, 1)))
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(Manifest(
        source_url="https://example.com/x.csv", fetched_at="2026-05-22T00:00:00Z",
        csv_sha256="0" * 64,
        cards=[CardMetadata(card_id="a", title="t", asset_type="PDF", agency="FBI",
                            asset_url="https://www.war.gov/medialink/ufo/a.pdf")],
    ).model_dump_json(by_alias=True))
    args = ["ocr", "run", "--manifest", str(manifest), "--engine", "llm", "--budget-usd"]
    return lambda cap: (CliRunner().invoke(app, [*args, cap]), sdk.pages)


def _transcribe(tmp_path: Path, monkeypatch, flag: str = "--cost-cap-usd") -> Paid:
    aai = test_transcribe_budget._Aai()
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
    monkeypatch.setattr(transcribe_client, "transcribe_file", aai)
    monkeypatch.setattr(transcribe_probe, "is_stereo", lambda _path, **_kw: False)
    monkeypatch.setattr(transcribe_probe, "audio_duration_s",
                        lambda _path, **_kw: test_transcribe_budget.HALF_HOUR_S)
    audio = tmp_path / "audio"
    audio.mkdir()
    (audio / "aud0.mp4").write_bytes(b"audio")
    args = ["transcribe", "run", "--manifest", str(test_transcribe_budget._manifest(tmp_path)),
            "--audio-dir", str(audio), "--out", str(tmp_path / "out"),
            "--live-smoke", "aud0", "--approval", APPROVAL, flag]
    return lambda cap: (CliRunner().invoke(app, [*args, cap]), aai.sent)


def _transcribe_alias(tmp_path: Path, monkeypatch) -> Paid:
    """``--budget-usd``, the older spelling of the same option."""
    return _transcribe(tmp_path, monkeypatch, "--budget-usd")


PAID = {
    "vision run --budget-usd": _vision,
    "clean run --budget-usd": _clean,
    "clean qc run --budget-usd": _clean_qc,
    "embed run --cost-cap-usd": _embed,
    "embed run --usd-per-million-tokens": _embed_rate,
    "ingest run --cost-cap-usd": _ingest,
    "ingest run --ocr-budget-usd": _ingest_ocr,
    "ocr run --budget-usd": _ocr,
    "transcribe run --cost-cap-usd": _transcribe,
    "transcribe run --budget-usd": _transcribe_alias,
}

# Set the data root themselves: a second patch of one ``settings`` attribute
# cannot be undone from pytest 9.2 (``tests/support/ocr_sdk.py``).
_SETS_DATA_ROOT = {_ingest, _ingest_ocr, _ocr}


@pytest.fixture(params=PAID)
def paid(request, tmp_path: Path, monkeypatch) -> tuple[str, Paid]:
    """One paid command's option name, and how to run it with a given cap."""
    build = PAID[request.param]
    if build not in _SETS_DATA_ROOT:
        monkeypatch.setattr(settings, "data_root", tmp_path)
    return request.param.split()[-1], build(tmp_path, monkeypatch)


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


def test_embed_without_a_rate_keeps_the_adapters(tmp_path: Path, monkeypatch) -> None:
    captured: dict = {}
    test_embed_cli._patch_pipeline_and_adapter(monkeypatch, captured)
    monkeypatch.setattr(settings, "data_root", tmp_path)
    result = CliRunner().invoke(
        app, [*_embed_args(tmp_path), "--approval", APPROVAL, "--cost-cap-usd", "1"])
    assert result.exit_code == 0, result.output
    assert captured["usd_per_million_tokens"] is None


# A dollar option: ``usd`` as a word anywhere in the name, so rates count too.
_DOLLAR_OPTION = re.compile(r"--(?:[a-z0-9]+-)*usd(?:-[a-z0-9]+)*")

# Only previews a cost and never spends; the preview itself refuses a bad rate.
_NEVER_SPENDS = {"transcribe asr-diff run --rate-usd-per-minute"}

_SCRIPT_OPTIONS = {
    *(f"{name} --max-spend-usd" for name in test_reocr_spend_cap.SCRIPTS),
    "run_ocr_benchmark.py --hard-cap-usd",  # test_run_ocr_benchmark.py
    "vision_model_bakeoff.py --hard-cap-usd",  # test_vision_model_bakeoff.py
    "draft_display_dates.py --budget-usd",  # test_script_paid_clients.py
}


def _dollar_options(command: click.Command, path: str = "") -> set[str]:
    """``"<command path> <option>"`` for every dollar option under ``command``."""
    if (subcommands := getattr(command, "commands", None)) is not None:
        return {
            found for name, sub in subcommands.items()
            for found in _dollar_options(sub, f"{path} {name}".strip())
        }
    return {
        f"{path} {opt}" for param in command.params for opt in param.opts
        if _DOLLAR_OPTION.fullmatch(opt)
    }


def _script_dollar_options() -> set[str]:
    """``"<file> <option>"`` for every dollar option a script declares."""
    scripts = Path(__file__).resolve().parents[2] / "scripts"
    return {
        f"{path.relative_to(scripts)} {node.value}"
        for path in scripts.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        and _DOLLAR_OPTION.fullmatch(node.value)
    }


def test_every_dollar_option_in_the_cli_is_covered_here() -> None:
    """A new paid command has to be added to ``PAID``."""
    assert _dollar_options(get_command(app)) == set(PAID) | _NEVER_SPENDS


def test_every_dollar_option_in_the_scripts_is_covered() -> None:
    """A new paid script needs its own refusal tests, then a line above."""
    assert _script_dollar_options() == _SCRIPT_OPTIONS
