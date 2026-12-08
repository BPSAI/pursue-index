"""``pursue ingest run --from-diff`` when OCR fails for some of its cards.

The cards that succeeded are embedded in the same run, because their new
``pdf_sha256`` takes them out of the next run's scope. A failed card keeps the
sha its rows were read from, which keeps it in scope until it succeeds.

OCR and embed run for real against fake engines; only the download is stubbed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import typer
from PIL import Image
from typer.testing import CliRunner

from pursue_index.cli.ingest_cli import ingest_app
from pursue_index.cli.ingest_from_diff import run_scoped_stages
from pursue_index.config import settings
from pursue_index.embed.pipeline import embed_run
from pursue_index.embed.voyage import EmbedResult
from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import pipeline as ocr_pipeline
from pursue_index.ocr import pooled as ocr_pooled
from pursue_index.scrape.manifest import save_manifest
from pursue_index.scrape.types import CardMetadata, Manifest

TRANCHE = "abc123def456" + "0" * 52
A, B = "00000000000000aa", "00000000000000bb"
WIDTH = {A: 1, B: 2}  # a rendered page carries its card as the image width


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeEmbedder:
    model = "fake"
    usd_per_million_tokens = 0.0

    def __init__(self) -> None:
        self.texts: list[str] = []

    def embed_texts(self, texts: list[str], input_type: str = "document") -> EmbedResult:
        self.texts.extend(texts)
        return EmbedResult(vectors=[[0.0, 1.0] for _ in texts], total_tokens=0)


class Corpus:
    """A and B, OCR'd and embedded from old bytes that upstream has replaced."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.broken = {B}
        self.embedder = FakeEmbedder()

    def stage(self) -> None:
        registry = []
        for card_id in (A, B):
            new = f"new {card_id}".encode()
            (self.root / f"{card_id}.pdf").write_bytes(new)
            registry.append({
                "card_id": card_id, "byte_sha256": _sha(new), "asset_filename": f"{card_id}.pdf",
            })
            out = settings.ocr_dir / card_id
            out.mkdir(parents=True)
            row = {"page": 1, "text": f"old {card_id}", "confidence": 90.0, "engine": "llm"}
            (out / "pages.jsonl").write_text(json.dumps(row) + "\n")
            (out / "meta.json").write_text(
                json.dumps({"status": "ok", "pdf_sha256": self.old_sha(card_id)})
            )
        (self.root / "registry.jsonl").write_text("".join(json.dumps(r) + "\n" for r in registry))
        (self.root / f"tranche-diff-{TRANCHE[:12]}.json").write_text(json.dumps({"summary": {}}))
        save_manifest(
            Manifest(
                source_url="https://example.com/data.csv", fetched_at="2026-01-01T00:00:00Z",
                csv_sha256=TRANCHE,
                cards=[
                    CardMetadata(card_id=c, title="t", asset_type="PDF", agency="a")
                    for c in (A, B)
                ],
            ),
            self.root / "latest.json",
        )
        embed_run(settings.ocr_dir, settings.embeddings_dir, self.embedder)
        self.embedder.texts.clear()

    @staticmethod
    def old_sha(card_id: str) -> str:
        return _sha(f"old {card_id}".encode())

    def ocr_image(self, img: Image.Image) -> tuple[str, float]:
        card_id = next(c for c, width in WIDTH.items() if width == img.width)
        if card_id in self.broken:
            raise RuntimeError("page broke")
        return f"new {card_id}", 90.0

    def run(self):  # type: ignore[no-untyped-def]
        self.embedder.texts.clear()
        return CliRunner().invoke(ingest_app, [
            "run", "--tranche", TRANCHE, "--from-diff", "--force",
            "--engine", "llm-dots", "--concurrency", "8",
            "--diff-dir", str(self.root), "--manifest", str(self.root / "latest.json"),
            "--aliases", str(self.root / "aliases.json"),
            "--asset-registry", str(self.root / "registry.jsonl"),
            "--worklist", str(self.root / "worklist.txt"),
        ])

    def scope(self) -> list[str]:
        lines = (self.root / "worklist.txt").read_text().splitlines()
        return [ln.split()[0] for ln in lines if ln and not ln.startswith("#")]

    def meta(self, card_id: str) -> dict:
        return json.loads((settings.ocr_dir / card_id / "meta.json").read_text())


@pytest.fixture
def corpus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Corpus:
    monkeypatch.setenv("PURSUE_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    made = Corpus(tmp_path)
    made.stage()

    promote = "pursue_index.cli.ingest_promote"
    monkeypatch.setattr(f"{promote}.is_tranche_approved", lambda *a, **k: True)
    monkeypatch.setattr(f"{promote}.locate_snapshot", lambda *a, **k: tmp_path / "latest.json")
    monkeypatch.setattr(f"{promote}.promote_snapshot", lambda *a, **k: [])
    monkeypatch.setattr("pursue_index.cli.download_ocr_cli.download_run", lambda **_kw: None)
    monkeypatch.setattr(ocr_pipeline, "asset_path_for", lambda c: tmp_path / f"{c.card_id}.pdf")
    monkeypatch.setattr(ocr_pooled, "page_count", lambda _path: 1)
    monkeypatch.setattr(
        ocr_pooled, "render_page", lambda path, _page, _dpi: Image.new("RGB", (WIDTH[path.stem], 1))
    )
    monkeypatch.setattr(ocr_llm, "ocr_image", made.ocr_image)
    monkeypatch.setattr("pursue_index.cli.embed_cli._make_embedder", lambda *a: made.embedder)
    return made


def test_the_next_run_takes_up_only_the_card_that_failed(corpus: Corpus) -> None:
    first = corpus.run()
    assert corpus.scope() == [A, B], first.output
    assert corpus.embedder.texts == [f"new {A}"], "A is embedded and B is not"
    assert first.exit_code == 1
    last_line = first.output.strip().splitlines()[-1]
    assert B in last_line and A not in last_line

    corpus.broken.clear()
    second = corpus.run()
    assert corpus.scope() == [B], second.output
    assert corpus.embedder.texts == [f"new {B}"]
    assert second.exit_code == 0, second.output
    assert corpus.meta(B)["pdf_sha256"] == _sha(f"new {B}".encode())


def test_a_card_that_keeps_failing_stays_in_scope(corpus: Corpus) -> None:
    for _ in range(3):
        result = corpus.run()
        assert B in corpus.scope(), result.output
        assert result.exit_code == 1, result.output
        meta = corpus.meta(B)
        assert meta["status"] == "failed"
        assert meta["pdf_sha256"] == corpus.old_sha(B)


def test_a_card_failing_its_first_ocr_records_the_bytes_it_read(corpus: Corpus) -> None:
    (settings.ocr_dir / B / "meta.json").unlink()
    (settings.ocr_dir / B / "pages.jsonl").unlink()
    ocr_pipeline.ocr_card(
        CardMetadata(card_id=B, title="t", asset_type="PDF", agency="a"),
        corpus.root / f"{B}.pdf", settings.ocr_dir / B, engine="llm",
        pool=None, force=True,
    )
    assert corpus.meta(B)["status"] == "failed"
    assert corpus.meta(B)["pdf_sha256"] == _sha(f"new {B}".encode())


def test_an_ocr_stage_that_never_started_embeds_nothing(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    embedded: list[object] = []

    def refuse(**_kw: object) -> None:
        raise typer.Exit(code=1)

    cli = "pursue_index.cli"
    monkeypatch.setattr(f"{cli}.download_ocr_cli.ocr_run", refuse)
    monkeypatch.setattr(f"{cli}.embed_cli.embed_run_cmd", lambda **kw: embedded.append(kw))
    with pytest.raises(typer.Exit):
        run_scoped_stages(corpus.root / "latest.json", corpus.root / "worklist.txt")
    assert embedded == []
