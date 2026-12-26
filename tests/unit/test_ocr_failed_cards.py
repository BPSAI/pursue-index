"""A card that fails keeps the rows it had, and the run reports it.

``pages.jsonl`` is only replaced by a complete new set of rows. A run that could
not call the API at all stops before it opens a card.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path

import anthropic
import pytest
from PIL import Image
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.config import settings
from pursue_index.config.credentials import MissingAPIKeyError
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.scrape.types import CardMetadata, Manifest

PAGES = 3
OLD_ROWS = '{"page": 1, "text": "old", "confidence": 91.0, "engine": "llm"}\n'
OLD_META = '{"status": "ok", "page_count": 1}'


def _card(card_id: str) -> CardMetadata:
    return CardMetadata(
        card_id=card_id, title="t", asset_type="PDF", agency="FBI",
        asset_url=f"https://www.war.gov/medialink/ufo/{card_id}.pdf",
    )


def _files(card_id: str) -> dict[str, str]:
    return {p.name: p.read_text() for p in (settings.ocr_dir / card_id).iterdir()}


@pytest.fixture
def manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Manifest:
    """Cards ``good`` and ``bad``, both already OCR'd. Page 2 of ``bad`` fails.
    A page's card travels as its image height (bad = 2), its number as width."""
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(ocr_pipeline, "asset_path_for", lambda c: tmp_path / f"{c.card_id}.pdf")

    def render(path: Path, page: int, _dpi: int) -> Image.Image:
        return Image.new("RGB", (page, 2 if path.stem == "bad" else 1))

    def rasterize(path: Path, dpi: int) -> Iterator[Image.Image]:
        return (render(path, page, dpi) for page in range(1, PAGES + 1))

    def engine(img: Image.Image, budget: object = None) -> tuple[str, float]:
        if img.size == (2, 2):
            raise RuntimeError("page 2 broke")
        return f"new {img.width}", 90.0

    monkeypatch.setattr(ocr_pooled, "page_count", lambda _path: PAGES)
    monkeypatch.setattr(ocr_pooled, "render_page", render)
    monkeypatch.setattr(ocr_pipeline, "rasterize_pdf", rasterize)
    monkeypatch.setattr(ocr_pipeline, "ocr_image", engine)
    monkeypatch.setattr(ocr_llm, "ocr_image", engine)
    monkeypatch.setattr("pursue_index.ocr.auto.is_gpu_extra_installed", lambda: False)
    for card_id in ("good", "bad"):
        (tmp_path / f"{card_id}.pdf").write_bytes(b"%PDF")
        out = settings.ocr_dir / card_id
        out.mkdir(parents=True)
        (out / "pages.jsonl").write_text(OLD_ROWS)
        (out / "meta.json").write_text(OLD_META)
    return Manifest(
        source_url="https://example.com/x.csv", fetched_at="2026-05-22T00:00:00Z",
        csv_sha256="0" * 64, cards=[_card("bad"), _card("good")],
    )


def _invoke(manifest: Manifest, tmp_path: Path, engine: str = "llm"):  # type: ignore[no-untyped-def]
    path = tmp_path / "manifest.json"
    path.write_text(manifest.model_dump_json(by_alias=True))
    return CliRunner().invoke(app, [
        "ocr", "run", "--manifest", str(path), "--engine", engine, "--force",
        "--budget-usd", "5",
    ])


@pytest.fixture
def clients_built(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """No key is configured, and the real page path runs up to the SDK client."""
    built: list[object] = []

    def client(**kwargs: object) -> None:
        built.append(kwargs)
        raise AssertionError("a client was built")

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(anthropic, "Anthropic", client)
    monkeypatch.setattr(ocr_llm, "_client", None)
    monkeypatch.setattr(
        ocr_llm, "ocr_image",
        lambda img, budget=None: ocr_llm.ocr_image_with_usage(img, budget)[:2],
    )
    return built


@pytest.mark.parametrize("engine", ["llm", "llm-dots", "auto"])
def test_without_a_key_a_forced_run_touches_no_card(
    engine: str, manifest: Manifest, clients_built: list[object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ocr_pipeline, "ocr_image", lambda _img: ("unsure", 0.0))
    raised: Exception | None = None
    try:
        asyncio.run(ocr_pipeline.ocr_all(manifest, engine=engine, force=True))
    except MissingAPIKeyError as exc:
        raised = exc
    for card_id in ("good", "bad"):
        assert _files(card_id) == {"pages.jsonl": OLD_ROWS, "meta.json": OLD_META}
    assert raised is not None
    assert clients_built == []


def test_without_a_key_the_command_fails_and_says_why(
    manifest: Manifest, tmp_path: Path, clients_built: list[object]
) -> None:
    result = _invoke(manifest, tmp_path)
    assert result.exit_code == 1
    assert "ANTHROPIC_API_KEY" in result.output
    assert clients_built == []


def test_a_local_engine_needs_no_key(
    manifest: Manifest, clients_built: list[object]
) -> None:
    manifest.cards = [_card("good")]
    asyncio.run(ocr_pipeline.ocr_all(manifest, engine="tesseract", force=True))
    assert len(_files("good")["pages.jsonl"].splitlines()) == PAGES


@pytest.mark.parametrize("pooled", [True, False])
@pytest.mark.parametrize("engine", ["llm", "llm-dots", "auto", "tesseract"])
def test_a_card_failing_midway_keeps_its_previous_rows(
    engine: str, pooled: bool, manifest: Manifest, tmp_path: Path
) -> None:
    pool = ocr_pooled.pool_for(engine, 2) if pooled else None
    ocr_pipeline.ocr_card(
        _card("bad"), tmp_path / "bad.pdf", settings.ocr_dir / "bad",
        engine=engine, force=True, pool=pool,
    )
    if pool is not None:
        pool.close()
    files = _files("bad")
    assert files["pages.jsonl"] == OLD_ROWS
    assert set(files) == {"pages.jsonl", "meta.json"}, "no partial file is left behind"
    meta = json.loads(files["meta.json"])
    assert meta["status"] == "failed", "so the next run takes the card up again"
    assert meta["page_count"] == 1


def test_the_command_fails_and_names_the_card_that_failed(
    manifest: Manifest, tmp_path: Path
) -> None:
    result = _invoke(manifest, tmp_path)
    assert result.exit_code == 1
    assert "1 card(s) failed OCR:\n  bad: RuntimeError: page 2 broke" in result.output
    assert len(_files("good")["pages.jsonl"].splitlines()) == PAGES, "the rest still ran"


def test_a_card_that_fails_outside_its_pages_is_named_too(
    manifest: Manifest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = ocr_pipeline.digest_pdf

    def digest(path: Path) -> tuple[str, int]:
        if path.stem == "bad":
            raise OSError("unreadable")
        return real(path)

    monkeypatch.setattr(ocr_pipeline, "digest_pdf", digest)
    result = _invoke(manifest, tmp_path)
    assert result.exit_code == 1
    assert "  bad: OSError: unreadable" in result.output
    assert _files("bad") == {"pages.jsonl": OLD_ROWS, "meta.json": OLD_META}
    assert len(_files("good")["pages.jsonl"].splitlines()) == PAGES, "the rest still ran"
