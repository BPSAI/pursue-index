"""File helpers for a card's ``meta.json`` and the PDF it describes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def _read_meta(out_dir: Path) -> dict[str, object]:
    """The card's ``meta.json``; empty when it is missing or unreadable."""
    meta_path = out_dir / "meta.json"
    if not meta_path.exists():
        return {}
    try:
        meta: dict[str, object] = json.loads(meta_path.read_text())
    except json.JSONDecodeError:
        return {}
    return meta


def is_done(out_dir: Path) -> bool:
    """True when ``out_dir`` holds a finished OCR run."""
    return _read_meta(out_dir).get("status") == "ok"


def recorded_pdf_sha(out_dir: Path) -> object:
    """The ``pdf_sha256`` an earlier run recorded, or ``None``."""
    return _read_meta(out_dir).get("pdf_sha256")


def failure_reason(out_dir: Path) -> str | None:
    """Why the OCR run that just wrote ``out_dir`` failed; ``None`` if it did not."""
    meta = json.loads((out_dir / "meta.json").read_text())
    return None if meta["status"] == "ok" else str(meta["error"])


def write_meta(meta_path: Path, meta: dict[str, object]) -> None:
    meta_path.write_text(json.dumps(meta, indent=2, default=str))


def digest_pdf(path: Path) -> tuple[str, int]:
    """``(sha256, size)``, read in chunks: a card stays open for its whole OCR
    run, so its source bytes must not stay in memory with it."""
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest(), fh.tell()
