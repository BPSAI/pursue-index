"""``pursue ocr run --budget-usd`` stops the run and says so.

The whole path is real down to the SDK client; only the renderer and the local
engines are faked.
"""

from __future__ import annotations

import asyncio
import json
import math
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import Result
from PIL import Image
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.config import settings
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.ocr.budget import MAX_CALL_USD, budget_for
from pursue_index.release.rates import OCR_MIN_CAP_USD
from pursue_index.scrape.types import CardMetadata, Manifest
from tests.support.ocr_sdk import (
    WORST_TOKENS,
    WORST_USD,
    Sdk,
    install_sdk,
    status_error,
)

OLD_ROWS = '{"page": 1, "text": "old", "confidence": 91.0, "engine": "llm"}\n'
CARDS = {"a": 3, "b": 4, "c": 2}  # pages per card
PAID = ["llm", "llm-dots", "auto"]


@pytest.fixture
def sdk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Sdk:
    """Three cards that were OCR'd before. Every rendered page is a new image."""

    def render(path: Path, page: int, _dpi: int) -> Image.Image:
        return Image.new("RGB", (page, 1 + list(CARDS).index(path.stem)))

    def rasterize(path: Path, dpi: int) -> Iterator[Image.Image]:
        return (render(path, page, dpi) for page in range(1, CARDS[path.stem] + 1))

    fake = install_sdk(monkeypatch)
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setattr(ocr_pipeline, "asset_path_for", lambda c: tmp_path / f"{c.card_id}.pdf")
    monkeypatch.setattr(ocr_pooled, "page_count", lambda path: CARDS[path.stem])
    monkeypatch.setattr(ocr_pooled, "render_page", render)
    monkeypatch.setattr(ocr_pipeline, "rasterize_pdf", rasterize)
    monkeypatch.setattr(ocr_pipeline, "ocr_image", lambda _img: ("unsure", 0.0))
    monkeypatch.setattr("pursue_index.ocr.auto.is_gpu_extra_installed", lambda: False)
    for card_id in CARDS:
        (tmp_path / f"{card_id}.pdf").write_bytes(b"%PDF")
        out = settings.ocr_dir / card_id
        out.mkdir(parents=True)
        (out / "pages.jsonl").write_text(OLD_ROWS)
        (out / "meta.json").write_text('{"status": "ok", "page_count": 1, "pdf_sha256": "old"}')
    return fake


def _manifest() -> Manifest:
    return Manifest(
        source_url="https://example.com/x.csv", fetched_at="2026-05-22T00:00:00Z",
        csv_sha256="0" * 64,
        cards=[
            CardMetadata(
                card_id=card_id, title="t", asset_type="PDF", agency="FBI",
                asset_url=f"https://www.war.gov/medialink/ufo/{card_id}.pdf",
            )
            for card_id in CARDS
        ],
    )


def _run(tmp_path: Path, engine: str, *extra: str) -> Result:
    """One card and one page at a time, so where the cap falls is fixed."""
    path = tmp_path / "manifest.json"
    path.write_text(_manifest().model_dump_json(by_alias=True))
    return CliRunner().invoke(app, [
        "ocr", "run", "--manifest", str(path), "--engine", engine, "--force",
        "--concurrency", "1", "--page-concurrency", "1", *extra,
    ])


def _meta(card_id: str) -> dict[str, object]:
    meta: dict[str, object] = json.loads((settings.ocr_dir / card_id / "meta.json").read_text())
    return meta


def _rows(card_id: str) -> str:
    return (settings.ocr_dir / card_id / "pages.jsonl").read_text()


def _assert_unfinished(card_id: str) -> None:
    meta = _meta(card_id)
    assert meta["status"] == "failed", "so the next run takes the card up again"
    assert "Cost cap" in str(meta["error"])
    assert meta["pdf_sha256"] == "old"
    assert _rows(card_id) == OLD_ROWS


@pytest.fixture
def worst(sdk: Sdk) -> Sdk:
    """Every page costs what its first request could at most, so a cap no lower
    than ``OCR_MIN_CAP_USD`` is reached within a few pages."""
    sdk.tokens = WORST_TOKENS
    return sdk


def test_a_worst_page_costs_what_its_request_reserves() -> None:
    assert pytest.approx(MAX_CALL_USD) == WORST_USD


@pytest.mark.parametrize("engine", PAID)
def test_the_cap_reached_mid_card(engine: str, worst: Sdk, tmp_path: Path) -> None:
    cap = 4.5 * WORST_USD
    result = _run(tmp_path, engine, "--budget-usd", str(cap))
    assert result.exit_code == 2, result.output
    assert worst.sent == 5, "three pages of a, two of b, and nothing after the cap"
    stop = f"BUDGET EXCEEDED: Cost cap ${cap:.4f} reached (running ${5 * WORST_USD:.4f})"
    assert stop in result.output
    assert len(_rows("a").splitlines()) == 3
    _assert_unfinished("b")
    assert _meta("b")["page_count"] == 2
    _assert_unfinished("c")

    again = _run(tmp_path, engine, "--budget-usd", "1")
    assert again.exit_code == 0, again.output
    assert worst.sent == sum(CARDS.values()), "pages already paid for come from the cache"


def test_the_cap_reached_between_cards(worst: Sdk, tmp_path: Path) -> None:
    """The minimum cap is passed by a's third and last page."""
    assert 2 * WORST_USD < OCR_MIN_CAP_USD <= 3 * WORST_USD
    result = _run(tmp_path, "llm-dots", "--budget-usd", str(OCR_MIN_CAP_USD))
    assert result.exit_code == 2, result.output
    assert worst.sent == 3
    assert _meta("a")["status"] == "ok"
    for card_id in "bc":
        _assert_unfinished(card_id)
        assert _meta(card_id)["page_count"] == 0


def test_a_cap_passed_by_the_last_page_is_still_reported(worst: Sdk, tmp_path: Path) -> None:
    result = _run(tmp_path, "llm", "--budget-usd", str(8.5 * WORST_USD))
    assert worst.sent == 9
    assert all(_meta(card_id)["status"] == "ok" for card_id in CARDS)
    assert result.exit_code == 2
    assert "BUDGET EXCEEDED" in result.output


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_rejected_key_is_free_and_reported_as_itself(
    status: int, sdk: Sdk, tmp_path: Path
) -> None:
    """Counted at its worst case, every request after the first two would reach
    the cap."""
    sdk.script = [status_error(status, f"rejected with {status}")] * 9
    result = _run(tmp_path, "llm-dots", "--budget-usd", str(OCR_MIN_CAP_USD))
    assert result.exit_code == 1, result.output
    assert f"rejected with {status}" in result.output
    assert "$0.0000 spent" in result.output
    assert "BUDGET EXCEEDED" not in result.output


@pytest.mark.parametrize(("status", "message"), [
    (400, "Your credit balance is too low to access the Anthropic API."),
    (413, "Request exceeds the maximum allowed number of bytes."),
])
def test_a_request_refused_before_processing_is_free_and_shows_the_api_error(
    status: int, message: str, sdk: Sdk, tmp_path: Path
) -> None:
    """Refused before any work, so it is free, and the cap is not what stopped the run."""
    sdk.script = [status_error(status, message)] * 9
    result = _run(tmp_path, "llm-dots", "--budget-usd", str(OCR_MIN_CAP_USD))
    assert result.exit_code == 1, result.output
    assert message in result.output
    assert "$0.0000 spent" in result.output
    assert "BUDGET EXCEEDED" not in result.output
    assert "Cost cap" not in result.output


def test_spend_is_printed_the_way_clean_prints_it(
    sdk: Sdk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _run(tmp_path, "llm", "--budget-usd", "1")
    assert done.exit_code == 0, done.output
    assert "OCR pass summary — $0.1620\n" in done.stdout
    assert "done: 3 cards, $0.1620 spent.\n" in done.stdout

    monkeypatch.setattr("pursue_index.ocr.llm._prompt_version", lambda: "new")
    sdk.tokens = WORST_TOKENS
    stopped = _run(tmp_path, "llm", "--budget-usd", str(OCR_MIN_CAP_USD))
    assert f"OCR pass summary — ${3 * WORST_USD:.4f}\n" in stopped.stdout
    assert f"stopped: 1 cards, ${3 * WORST_USD:.4f} spent.\n" in stopped.stdout


@pytest.mark.parametrize("engine", PAID)
@pytest.mark.parametrize("value", [None, "0", "-1", "nan", "inf"])
def test_a_paid_engine_is_refused_without_a_usable_cap(
    value: str | None, engine: str, sdk: Sdk, tmp_path: Path
) -> None:
    result = _run(tmp_path, engine, *(["--budget-usd", value] if value else []))
    assert result.exit_code == 2
    assert f"--budget-usd: OCR engine '{engine}' is paid" in result.output
    assert sdk.sent == 0
    assert all(_meta(c)["status"] == "ok" and _rows(c) == OLD_ROWS for c in CARDS)


@pytest.mark.parametrize("engine", PAID)
def test_a_cap_below_one_page_and_its_retry_is_refused(
    engine: str, sdk: Sdk, tmp_path: Path
) -> None:
    result = _run(tmp_path, engine, "--budget-usd", "0.2")
    assert result.exit_code == 2
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert (
        "--budget-usd: a paid OCR cap must be at least $0.21, one page's first request "
        "plus its retry; got $0.20"
    ) in result.output
    assert sdk.sent == 0
    assert all(_meta(c)["status"] == "ok" and _rows(c) == OLD_ROWS for c in CARDS)


def test_the_default_engine_is_refused_without_a_cap(sdk: Sdk, tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    path.write_text(_manifest().model_dump_json(by_alias=True))
    result = CliRunner().invoke(app, ["ocr", "run", "--manifest", str(path), "--force"])
    assert result.exit_code == 2
    assert "--budget-usd" in result.output
    assert sdk.sent == 0


def test_a_model_without_a_pinned_price_is_refused(
    sdk: Sdk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "ocr_llm_model", "claude-unpriced")
    result = _run(tmp_path, "llm", "--budget-usd", "1")
    assert result.exit_code == 2
    assert "claude-unpriced" in result.output
    assert sdk.sent == 0


@pytest.mark.parametrize("extra", [[], ["--budget-usd", "0"]])
def test_a_free_engine_needs_no_cap(extra: list[str], sdk: Sdk, tmp_path: Path) -> None:
    result = _run(tmp_path, "tesseract", *extra)
    assert result.exit_code == 0, result.output
    assert "spent" not in result.output
    assert [len(_rows(c).splitlines()) for c in CARDS] == list(CARDS.values())
    assert sdk.sent == 0


def test_an_interrupted_run_sends_no_page_that_was_waiting_for_room(sdk: Sdk) -> None:
    """At the minimum cap, three requests' reservations (MAX_CALL_USD each) pass
    it, so three are in flight and the other six pages are waiting for room."""
    in_room = math.floor(OCR_MIN_CAP_USD / MAX_CALL_USD) + 1
    assert in_room == 3
    sdk.delay = 1.0
    full = threading.Event()
    sdk.on_send = lambda live: full.set() if live == in_room else None
    budget = budget_for("llm", OCR_MIN_CAP_USD)

    async def interrupted_run() -> None:
        run = asyncio.create_task(ocr_pipeline.ocr_all(
            _manifest(), engine="llm", force=True, concurrency=len(CARDS),
            page_concurrency=sum(CARDS.values()), budget=budget,
        ))
        assert await asyncio.to_thread(full.wait, 5)
        run.cancel()
        with pytest.raises(asyncio.CancelledError):
            await run

    asyncio.run(interrupted_run())  # returns once the card threads have ended
    assert sdk.sent == in_room
