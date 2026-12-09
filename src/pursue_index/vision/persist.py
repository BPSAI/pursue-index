"""Committing a vision run's pages to disk (split from ``run``).

A page is committed as soon as it is described: its sidecar is replaced
atomically, then the card is listed in the index. An interrupt therefore costs
at most the call in flight, and nothing already paid for is bought again. A
page that cannot be committed stops the run, since the next one it bought could
not be kept either.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pursue_index import get_logger
from pursue_index.vision.clips import VIDEO_SIDECAR, with_clips
from pursue_index.vision.eligibility import VIDEO_KEYFRAME, CoverageKey, EligibleItem
from pursue_index.vision.index import register_cards
from pursue_index.vision.sidecar import (
    ObservationsWriteError,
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


def require_usable(out_dir: Path, cards: Mapping[str, list[EligibleItem]]) -> None:
    """Refuse a run over a sidecar it could not add to, before any call.

    A damaged one may hold pages already paid for. One of the other kind would
    end up with image and video descriptions in one file, where the review
    record covers only the image ones.
    """
    for card_id, items in cards.items():
        path = out_dir / f"{card_id}.json"
        if not path.exists():
            continue
        holds_video = read_sidecar(path).get("kind") == VIDEO_SIDECAR
        if any((i.kind == VIDEO_KEYFRAME) != holds_video for i in items):
            raise UnreadableObservationsError(
                f"{path} would hold both image and video descriptions. "
                "Leave this card out of the run, or move the file away first."
            )


def list_finished(
    index_path: Path, items: Iterable[EligibleItem], produced: set[CoverageKey]
) -> None:
    """List the cards an earlier run described, in case it was cut off before listing them."""
    finished = [i for i in items if i.coverage_key in produced]
    for video in (False, True):
        ids = [i.card_id for i in finished if (i.kind == VIDEO_KEYFRAME) == video]
        register_cards(index_path, ids, video=video)


@dataclass
class PageWriter:
    """Writes each described page into its card's sidecar and lists the card."""

    out_dir: Path
    model: str
    session_id: str | None
    failures: list[tuple[CoverageKey, str]] = field(default_factory=list)

    def commit(self, item: EligibleItem, page: dict[str, Any]) -> None:
        """Commit one page, or raise ``ObservationsWriteError`` naming the file.

        A page whose sidecar was not written is also recorded as a failure. One
        that only the index is missing is on disk, and a later run lists it.
        """
        try:
            self._write(item, page)
        except Exception as exc:
            self.failures.append((item.coverage_key, f"{type(exc).__name__}: {exc}"))
            log.warning("vision.card.not_written", card_id=item.card_id, error=str(exc))
            raise ObservationsWriteError(self.out_dir / f"{item.card_id}.json", exc) from exc
        register_cards(
            self.out_dir / "index.json", [item.card_id], video=item.kind == VIDEO_KEYFRAME
        )
        log.info("vision.page.written", card_id=item.card_id, page=item.page)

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
