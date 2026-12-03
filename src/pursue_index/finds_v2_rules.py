"""Soft drafting-standard checks for `/finds` entries (warnings only)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class PublishedText:
    """Published page text and card types, read once per run."""

    pages: Mapping[str, Mapping[int, str]] = field(default_factory=dict)
    card_types: Mapping[str, str] = field(default_factory=dict)


def load_published_text(root: Path) -> PublishedText | None:
    return None


def v2_warnings(text: str, published: PublishedText | None = None) -> list[str]:
    return []
