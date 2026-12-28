"""Two documents on a temporary data root, for ``pursue ingest run --from-diff``.

OCR and embed run for real against fake engines; only the download is stubbed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from pursue_index.cli.ingest_cli import ingest_app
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


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeEmbedder:
    model = "voyage-3"  # settings.embed_model, the index the scope reads
    usd_per_million_tokens = 0.06  # a rate of 0 is refused: no cap could stop it

    def __init__(self) -> None:
        self.texts: list[str] = []
        self.error: BaseException | None = None

    def embed_texts(self, texts: list[str], input_type: str = "document") -> EmbedResult:
        if self.error is not None:
            raise self.error
        self.texts.extend(texts)
        return EmbedResult(vectors=[[0.0, 1.0] for _ in texts], total_tokens=0)


APPROVAL = "https://github.com/BPSAI/pursue-index/issues/1#issuecomment-1"


class Corpus:
    """A and B, OCR'd and embedded from old bytes that upstream has replaced."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.broken = {B}
        self.embedder = FakeEmbedder()
        self.ocr_calls: list[str] = []

    def stage(self) -> None:
        registry = []
        for card_id in (A, B):
            new = f"new {card_id}".encode()
            (self.root / f"{card_id}.pdf").write_bytes(new)
            registry.append({
                "card_id": card_id, "byte_sha256": sha(new), "asset_filename": f"{card_id}.pdf",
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
        return sha(f"old {card_id}".encode())

    def ocr_image(self, img: Image.Image, budget: object = None) -> tuple[str, float]:
        card_id = next(c for c, width in WIDTH.items() if width == img.width)
        self.ocr_calls.append(card_id)
        if card_id in self.broken:
            raise RuntimeError("page broke")
        return f"new {card_id}", 90.0

    def run(  # type: ignore[no-untyped-def]
        self, *extra: str, ocr_budget_usd: float | None = 5.0, approval: str | None = APPROVAL,
    ):
        self.embedder.texts.clear()
        self.ocr_calls.clear()
        if ocr_budget_usd is not None:
            extra = (*extra, "--ocr-budget-usd", str(ocr_budget_usd))
        if approval is not None:
            extra = (*extra, "--approval", approval)
        return CliRunner().invoke(ingest_app, [
            "run", "--tranche", TRANCHE, "--from-diff", "--force",
            "--engine", "llm-dots", "--concurrency", "8",
            "--diff-dir", str(self.root), "--manifest", str(self.root / "latest.json"),
            "--aliases", str(self.root / "aliases.json"),
            "--asset-registry", str(self.root / "registry.jsonl"),
            "--worklist", str(self.root / "worklist.txt"), *extra,
        ])

    def scope(self) -> list[str]:
        lines = (self.root / "worklist.txt").read_text().splitlines()
        return [ln.split()[0] for ln in lines if ln and not ln.startswith("#")]

    def meta(self, card_id: str) -> dict:
        return json.loads((settings.ocr_dir / card_id / "meta.json").read_text())


def staged_corpus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Corpus:
    """The corpus on disk, with the gate, the download and both engines faked."""
    monkeypatch.setenv("PURSUE_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("VOYAGE_API_KEY", "test-key")  # the embed preflight reads its source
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
