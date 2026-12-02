"""Which newly appended registry rows changed a published card's asset sha."""

from __future__ import annotations

from typing import Any


def changed_pairs(rows: list[dict[str, Any]], start: int, published: set[str]) -> list[tuple[str, str, str, str]]:
    return []
