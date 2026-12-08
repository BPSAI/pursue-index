"""Which published cards still need embedding.

A card is done only when every page's vector was built from the page's current
text. The embed index records the hash of the text behind each vector
(``text_sha``), so this compares those hashes with the text the embed stage
would read now. It does not ask which bytes OCR last read: OCR records those
before embed starts, so they say nothing about the vectors.
"""

from __future__ import annotations

import json
from pathlib import Path

from pursue_index.embed.image_observations import load_observation_text
from pursue_index.embed.store import iter_card_pages, load_existing_index, without_current_vector

__all__ = ["cards_to_embed"]


def cards_to_embed(
    manifest: Path, data_root: Path, model_id: str, image_observations_index: Path
) -> list[str]:
    """Manifest cards with a page whose vector is missing or built from other text.

    Cards outside the manifest are not published, so their leftover OCR output
    is not work. Before a first promotion there is no manifest, and without an
    OCR directory there is no current text to compare.
    """
    ocr_dir = data_root / "ocr"
    if not (manifest.is_file() and ocr_dir.is_dir()):
        return []
    cards = json.loads(manifest.read_text(encoding="utf-8"))["cards"]
    published = {c["card_id"] for c in cards}
    rows = iter_card_pages(ocr_dir, load_observation_text(image_observations_index))
    seen, _dim = load_existing_index(data_root / "embeddings" / model_id / "index.json")
    stale = without_current_vector([r for r in rows if r.card_id in published], seen)
    return sorted({r.card_id for r in stale})
