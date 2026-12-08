"""Committing a vision run's pages to disk (split from ``run``).

A page is committed as soon as it is described: its sidecar is replaced
atomically, then the card is listed in the index. An interrupt therefore costs
at most the call in flight, and nothing already paid for is bought again.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.vision.clips import with_clips
from pursue_index.vision.eligibility import CoverageKey, EligibleItem
from pursue_index.vision.index import register_cards
from pursue_index.vision.sidecar import (
    UnreadableObservationsError,
    build_sidecar,
    validate_sidecar,
)
from pursue_index.vision.supersede import write_atomic

log = get_logger(__name__)


def read_sidecar(path: Path) -> dict[str, Any]:
    """The sidecar at ``path``; ``UnreadableObservationsError`` names one that is damaged."""
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        validate_sidecar(data)
    except (OSError, ValueError) as exc:  # JSON, UTF-8 and schema errors are ValueErrors
        raise UnreadableObservationsError(
            f"unreadable sidecar {path}: {exc}. Restore or remove it, then run again."
        ) from exc
    return data


def require_readable(out_dir: Path, card_ids: Iterable[str]) -> None:
    """Refuse a run over a damaged sidecar: its pages may already be paid for."""
    for card_id in card_ids:
        path = out_dir / f"{card_id}.json"
        if path.exists():
            read_sidecar(path)


@dataclass
class PageWriter:
    """Writes each described page into its card's sidecar and lists the card."""

    out_dir: Path
    model: str
    session_id: str | None
    failures: list[tuple[CoverageKey, str]] = field(default_factory=list)

    def commit(self, item: EligibleItem, page: dict[str, Any]) -> bool:
        """Commit one page; False when its sidecar could not be written.

        A card that cannot be written is recorded as a failure and costs only
        itself. A failure to update the index is raised: describing more cards
        would not make them searchable, and a later run lists what is on disk.
        """
        try:
            self._write(item, page)
        except Exception as exc:  # one card's trouble is its own
            self.failures.append((item.coverage_key, f"{type(exc).__name__}: {exc}"))
            log.warning("vision.card.not_written", card_id=item.card_id, error=str(exc))
            return False
        register_cards(self.out_dir / "index.json", [item.card_id])
        log.info("vision.page.written", card_id=item.card_id, page=item.page)
        return True

    def _write(self, item: EligibleItem, page: dict[str, Any]) -> None:
        """Start the card's sidecar, or append to it.

        A video sidecar's per-clip text is rebuilt from all its keyframe pages,
        so a clip completed by a later run reads the same as one done in one.
        """
        path = self.out_dir / f"{item.card_id}.json"
        if path.exists():
            sidecar = read_sidecar(path)
            sidecar["pages"] = [*sidecar["pages"], page]
            validate_sidecar(sidecar)
        else:
            sidecar = build_sidecar(
                card_id=item.card_id, title=item.title, model=self.model,
                pages=[page], session_id=self.session_id,
            )
        write_atomic(path, with_clips(sidecar))
