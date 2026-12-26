"""A page the content filter blocked is charged once, not on every re-run.

The whole path is real down to the SDK client; only the renderer and dots.mocr
are faked. One card of 20 pages, where page ``n`` is ``n`` pixels wide.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import pytest
from click.testing import Result
from PIL import Image
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.config import settings
from pursue_index.ocr import dots as ocr_dots
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.ocr.budget import MAX_CALL_USD
from pursue_index.release.rates import OCR_MIN_CAP_USD
from pursue_index.scrape.types import CardMetadata, Manifest
from tests.support.ocr_sdk import PAGE_USD, Sdk, install_sdk, status_error

PAGES = 20
CAP = 0.8618  # room for 7 blocked pages
CARD = "a"


@pytest.fixture
def sdk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Sdk:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setattr(ocr_pipeline, "asset_path_for", lambda _card: tmp_path / "a.pdf")
    monkeypatch.setattr(ocr_pooled, "page_count", lambda _path: PAGES)
    monkeypatch.setattr(
        ocr_pooled, "render_page", lambda _path, page, _dpi: Image.new("RGB", (page, 1))
    )
    monkeypatch.setattr(ocr_dots, "ocr_image", lambda _img: ("from dots", 80.0))
    monkeypatch.setattr(ocr_dots, "engine_version", lambda: "test")
    (tmp_path / "a.pdf").write_bytes(b"%PDF")
    card = CardMetadata(
        card_id=CARD, title="t", asset_type="PDF", agency="FBI",
        asset_url="https://www.war.gov/medialink/ufo/a.pdf",
    )
    manifest = Manifest(
        source_url="https://example.com/x.csv", fetched_at="2026-05-22T00:00:00Z",
        csv_sha256="0" * 64, cards=[card],
    )
    (tmp_path / "manifest.json").write_text(manifest.model_dump_json(by_alias=True))
    return install_sdk(monkeypatch)


def _run(*extra: str, engine: str = "llm-dots", cap: float = 10.0) -> Result:
    return CliRunner().invoke(app, [
        "ocr", "run", "--manifest", str(settings.data_root / "manifest.json"), "--force",
        "--engine", engine, "--budget-usd", str(cap), *extra,
    ])


def _engines() -> list[str]:
    rows = (settings.ocr_dir / CARD / "pages.jsonl").read_text().splitlines()
    return [json.loads(row)["engine"] for row in rows]


@pytest.mark.parametrize("page_concurrency", ["1", "16"])
@pytest.mark.parametrize("blocked", [7, 10, 20])
def test_re_running_a_capped_run_finishes(blocked: int, page_concurrency: str, sdk: Sdk) -> None:
    """The cap covers at most 7 blocked pages, so 20 need three runs; a fourth
    may be needed to read the last pages."""
    sdk.blocked = set(range(1, blocked + 1))
    runs = []
    while not runs or (runs[-1].exit_code == 2 and len(runs) < 4):
        runs.append(_run("--page-concurrency", page_concurrency, cap=CAP))
    assert runs[-1].exit_code == 0, runs[-1].output
    assert _engines() == ["dots"] * blocked + ["llm"] * (PAGES - blocked)
    assert sorted(sdk.pages) == list(range(1, PAGES + 1)), "every page was sent exactly once"


def test_a_refused_page_is_not_sent_or_charged_again(sdk: Sdk) -> None:
    sdk.blocked = {3}
    first = _run()
    assert f"${MAX_CALL_USD + 19 * PAGE_USD:.4f} spent" in first.output
    again = _run()
    assert again.exit_code == 0, again.output
    assert "$0.0000 spent" in again.output
    assert sdk.sent == PAGES
    assert _engines()[2] == "dots"


def test_retry_refused_sends_the_page_again_under_the_cap(sdk: Sdk) -> None:
    # Each blocked request is charged MAX_CALL_USD; the minimum cap is reached by
    # the third, so one more blocked page is left unsent.
    in_cap = math.ceil(OCR_MIN_CAP_USD / MAX_CALL_USD)
    assert in_cap == 3
    refused = list(range(3, 3 + in_cap + 1))
    sdk.blocked = set(refused)
    _run()
    sdk.pages.clear()
    capped = _run("--retry-refused", "--page-concurrency", "1", cap=OCR_MIN_CAP_USD)
    assert capped.exit_code == 2, capped.output
    assert sdk.pages == refused[:in_cap], "the retries are charged, and the cap stops the next"
    assert "re-run without --retry-refused" in capped.output

    sdk.blocked = set()
    sdk.pages.clear()
    assert _run("--retry-refused").exit_code == 0
    assert sorted(sdk.pages) == refused, "pages already read still come from the cache"
    assert _engines() == ["llm"] * PAGES
    assert _run().exit_code == 0
    assert len(sdk.pages) == len(refused), "the answer replaces the refusal"


def test_retry_refused_sends_identical_pages_once(
    sdk: Sdk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        ocr_pooled, "render_page", lambda _path, _page, _dpi: Image.new("RGB", (3, 1))
    )
    sdk.blocked = {3}
    assert _run().exit_code == 0
    assert sdk.sent == 1
    assert _run("--retry-refused").exit_code == 0
    assert sdk.sent == 2


def test_another_model_is_sent_the_page(sdk: Sdk, monkeypatch: pytest.MonkeyPatch) -> None:
    sdk.blocked = {3}
    _run()
    sdk.pages.clear()
    monkeypatch.setattr(settings, "ocr_llm_model", "claude-haiku-4-5")
    assert _run().exit_code == 0
    assert sdk.pages == [3]


def test_another_prompt_is_sent_the_page(sdk: Sdk, monkeypatch: pytest.MonkeyPatch) -> None:
    sdk.blocked = {3}
    _run()
    sdk.pages.clear()
    monkeypatch.setattr("pursue_index.ocr.llm._SYSTEM_PROMPT", "a new prompt")
    assert _run().exit_code == 0
    assert 3 in sdk.pages


def test_a_filter_block_is_known_by_its_body_not_its_status(sdk: Sdk) -> None:
    """The refusal check reads the error's type, as the filter detection does."""
    blocked = status_error(422, "request refused")
    blocked.body = {"type": "error", "error": {"type": "content_filter", "message": "refused"}}
    sdk.script = [blocked]
    first = _run("--page-concurrency", "1")
    assert first.exit_code == 0, first.output
    assert _engines()[0] == "dots"
    assert f"${MAX_CALL_USD + 19 * PAGE_USD:.4f} spent" in first.output

    again = _run()
    assert again.exit_code == 0, again.output
    assert sdk.sent == PAGES, "the refusal was remembered, so the page was not sent again"


@pytest.mark.skipif(os.geteuid() == 0, reason="root can write to a read-only directory")
def test_a_refusal_that_cannot_be_saved_still_sends_the_page_to_dots(
    sdk: Sdk, monkeypatch: pytest.MonkeyPatch
) -> None:
    warnings: list[str] = []

    class _Log:
        def warning(self, event: str, **_kw: object) -> None:
            warnings.append(event)

        def info(self, *_a: object, **_kw: object) -> None:
            pass

        debug = info

    monkeypatch.setattr(ocr_llm, "log", _Log())
    sdk.blocked = set(range(1, PAGES + 1))
    cache = settings.ocr_dir / ".llm-cache"
    cache.mkdir(parents=True)
    cache.chmod(0o500)
    try:
        result = _run()
    finally:
        cache.chmod(0o700)
    assert result.exit_code == 0, result.output
    assert _engines() == ["dots"] * PAGES
    assert warnings.count("ocr.llm.refusal_not_saved") == PAGES


def test_without_a_fallback_the_card_fails_and_names_the_option(sdk: Sdk) -> None:
    sdk.blocked = {3}
    _run(engine="llm")
    sent = sdk.pages.count(3)
    again = _run(engine="llm")
    assert again.exit_code == 1, again.output
    assert "--retry-refused" in again.output
    assert sdk.pages.count(3) == sent == 1
