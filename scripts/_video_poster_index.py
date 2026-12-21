"""``video-posters/index.json`` for build_video_posters.py: read and write.

The index maps ``card_id`` to its poster filename (``posters``, what the
gallery reads) and to the ``byte_sha256`` each poster was extracted from
(``sources``), with a ``count``.
"""

from __future__ import annotations

import json
from pathlib import Path

__all__ = ["load_index", "load_source_shas", "save_index"]


def _read_index(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def load_index(path: Path) -> dict[str, str]:
    """The ``card_id → poster filename`` map the gallery reads."""
    return dict(_read_index(path).get("posters", {}))


def load_source_shas(path: Path) -> dict[str, str]:
    """The ``card_id → byte_sha256`` the poster on disk was extracted from.

    Absent for an index written before posters recorded their source, in
    which case every card reads as stale and is regenerated once.
    """
    return dict(_read_index(path).get("sources", {}))


def save_index(path: Path, mapping: dict[str, str], sources: dict[str, str]) -> None:
    payload = {
        "posters": mapping,
        "sources": sources,
        "count": len(mapping),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2))
