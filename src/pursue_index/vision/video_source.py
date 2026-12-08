"""Where a VID row's clip is read from for the vision stage.

Clips are archived content-addressed (``r2-mirror/archive/<sha>.mp4``) and the
asset-bytes registry names each card's bytes. Planning only resolves the path:
the clips are large, so the bytes are checked against the registry sha when a
frame is loaded (``vision.render``), not for a no-spend preview.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from pursue_index.config import settings
from pursue_index.scrape.types import CardMetadata
from pursue_index.vision import img_source

_EXT = ".mp4"


def load_clip_rows(registry_path: Path | None = None) -> dict[str, list[dict]]:
    """``{card_id: registry rows}`` of the served ``.mp4`` bytes, oldest first."""
    path = registry_path if registry_path is not None else img_source.default_registry_path()
    clips: dict[str, list[dict]] = {}
    if not path.exists():
        return clips
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if (
            isinstance(row, dict) and row.get("card_id") and row.get("byte_sha256")
            and str(row.get("current_key") or "").endswith(_EXT)
        ):
            clips.setdefault(str(row["card_id"]), []).append(row)
    return clips


def resolve_clip(
    card: CardMetadata, rows: Sequence[dict], *, shared_id: bool
) -> tuple[Path | None, str | None]:
    """``(mirror path, sha256)`` of the row's newest clip, or ``(None, None)``.

    ``shared_id`` says other VID rows use this card_id. The registry is keyed
    by card_id, so then only a registry row naming this row's own
    ``dvids_video_id`` is its clip; another row's clip never stands in.
    """
    if shared_id:
        rows = [r for r in rows if card.dvids_video_id
                and str(r.get("dvids_video_id")) == str(card.dvids_video_id)]
    if not rows:
        return None, None
    row = rows[-1]
    sha = str(row["byte_sha256"])
    try:
        path = img_source.mirror_path_for(
            settings.r2_mirror_dir, {"archive_key": f"archive/{sha}{_EXT}", **row}
        )
    except img_source.BadArchiveKeyError:
        return None, None
    return (path, sha) if path.suffix == _EXT else (None, None)
