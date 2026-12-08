"""File helpers for a card's ``meta.json`` and the PDF it describes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def is_done(out_dir: Path) -> bool:
    """True when ``out_dir`` holds a finished OCR run."""
    meta_path = out_dir / "meta.json"
    if not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text())
    except json.JSONDecodeError:
        return False
    return meta.get("status") == "ok"


def write_meta(meta_path: Path, meta: dict[str, object]) -> None:
    meta_path.write_text(json.dumps(meta, indent=2, default=str))


def digest_pdf(path: Path) -> tuple[str, int]:
    """``(sha256, size)``, read in chunks: a card stays open for its whole OCR
    run, so its source bytes must not stay in memory with it."""
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest(), fh.tell()
