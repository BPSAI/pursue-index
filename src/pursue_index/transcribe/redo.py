"""Narrow redo of a channel-duplicated transcript (``--redo-channel-duplicated``).

A card's sidecar may be replaced only when its meta says it ran multichannel,
its stored utterances fail ``looks_channel_duplicated``, and no committed find
cites its pages. The old files are moved (never deleted) into
``<card>/superseded/<UTC timestamp>/`` and moved back if the new run fails.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from pursue_index import get_logger
from pursue_index.transcribe.anchors import find_citations
from pursue_index.transcribe.pages import _read_meta
from pursue_index.transcribe.run import looks_channel_duplicated
from pursue_index.transcribe.utterances_store import read_utterances

SUPERSEDED_DIR = "superseded"
RESTORING_MARKER = "RESTORING"
_log = get_logger(__name__)

# A rendered page block: "<label>: <text>" (``pages._render_block``), blocks
# separated by a blank line; a one-letter diarization label renders as
# "Speaker X".
_BLOCK = re.compile(r"^(?:Speaker (?P<letter>[A-Za-z])|(?P<label>[^:\n]{1,40})): (?P<text>.*)\Z", re.S)


class RedoRefusedError(Exception):
    """A redo condition is unmet; the message is the one-line reason."""


def redo_refusal(card_id: str, out_dir: Path, repo_root: Path) -> str | None:
    """One line naming the unmet redo condition, or ``None`` when all three hold."""
    card_dir = out_dir / card_id
    complete_interrupted_restore(card_dir)
    meta = _read_meta(card_dir / "meta.json")
    rows = [r for r in meta.get("rows", []) if isinstance(r, dict)]
    if not rows or not all(r.get("multichannel") is True for r in rows):
        return f"{card_id} did not run multichannel, so it is not a channel duplicate"
    try:
        utterances = read_utterances(card_dir, meta)
    except (OSError, ValueError):
        utterances = []
    if not utterances:
        # Sidecars written before the utterance store existed keep only pages.
        utterances = utterances_from_pages(card_dir)
    if not looks_channel_duplicated(utterances):
        return f"{card_id}'s stored transcript passes the channel-duplication check"
    if cited := find_citations(card_id, repo_root):
        return f"{card_id}'s pages are cited by {', '.join(cited)}"
    return None


def utterances_from_pages(card_dir: Path) -> list[dict[str, object]]:
    """Speaker-labelled utterances rebuilt from ``pages.jsonl`` (the inverse of
    ``pages._render_block``), for a sidecar that predates the utterance store.

    One utterance per rendered block, so consecutive same-speaker turns come back
    merged; that is enough for the channel-duplication check. Missing or
    unreadable pages give ``[]``.
    """
    try:
        lines = (card_dir / "pages.jsonl").read_text(encoding="utf-8").splitlines()
        texts = [str(json.loads(line).get("text") or "") for line in lines if line.strip()]
    except (OSError, ValueError, AttributeError):
        return []
    out: list[dict[str, object]] = []
    for text in texts:
        for block in text.split("\n\n"):
            match = _BLOCK.match(block.strip())
            if match:
                speaker = match.group("letter") or match.group("label")
                out.append({"speaker": speaker, "text": match.group("text").strip()})
    return out


def supersede_sidecar(card_dir: Path, now: datetime | None = None) -> Path:
    """Move every file of the sidecar into ``superseded/<UTC timestamp>/``."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%S%fZ")
    dest = card_dir / SUPERSEDED_DIR / stamp
    dest.mkdir(parents=True)
    for entry in sorted(card_dir.iterdir()):
        if entry.name != SUPERSEDED_DIR:
            os.replace(entry, dest / entry.name)
    return dest


def _clear_failed_run(card_dir: Path, keep: set[str]) -> None:
    for entry in list(card_dir.iterdir()):
        if entry.name == SUPERSEDED_DIR or entry.name in keep:
            continue
        shutil.rmtree(entry) if entry.is_dir() else entry.unlink()


def _finish_restore(card_dir: Path, superseded: Path, originals: list[str]) -> None:
    """Clear the failed run, move the superseded files back, drop the marker last.

    ``originals`` are the names the superseded dir held when the marker was
    written; those no longer in it were already moved back and are kept.
    """
    pending = {e.name for e in superseded.iterdir()} if superseded.is_dir() else set()
    _clear_failed_run(card_dir, {n for n in originals if n not in pending})
    for name in sorted(pending):
        os.replace(superseded / name, card_dir / name)
    marker = card_dir / SUPERSEDED_DIR / RESTORING_MARKER
    marker.unlink(missing_ok=True)
    if superseded.is_dir():
        superseded.rmdir()
    parent = card_dir / SUPERSEDED_DIR
    if parent.is_dir() and not any(parent.iterdir()):
        parent.rmdir()


def restore_sidecar(card_dir: Path, superseded: Path) -> None:
    """Undo ``supersede_sidecar``: clear whatever the failed run left, move back.

    Crash-safe: a marker naming ``superseded`` is written before anything is
    deleted and removed last, so ``complete_interrupted_restore`` can finish it.
    """
    originals = sorted(e.name for e in superseded.iterdir())
    marker = card_dir / SUPERSEDED_DIR / RESTORING_MARKER
    marker.write_text("\n".join([superseded.name, *originals]) + "\n", encoding="utf-8")
    _finish_restore(card_dir, superseded, originals)


def complete_interrupted_restore(card_dir: Path) -> bool:
    """Finish a restore a crash interrupted; ``True`` when there was one."""
    marker = card_dir / SUPERSEDED_DIR / RESTORING_MARKER
    try:
        lines = marker.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    if not lines:
        return False
    superseded = card_dir / SUPERSEDED_DIR / lines[0]
    _finish_restore(card_dir, superseded, lines[1:])
    _log.info("transcribe.redo.restore_healed", card_id=card_dir.name, superseded=lines[0])
    return True


def redo_run[T](
    card_id: str, out_dir: Path, repo_root: Path,
    run: Callable[[], T], succeeded: Callable[[T], bool],
) -> tuple[T, Path, bool]:
    """Supersede ``card_id``'s sidecar, ``run``, and restore it if the run fails.

    Returns ``(result, superseded_dir, restored)``. Raises ``RedoRefusedError``
    (touching nothing) when a condition is unmet; an exception from ``run``
    restores the old files and propagates.
    """
    if reason := redo_refusal(card_id, out_dir, repo_root):
        raise RedoRefusedError(reason)
    card_dir = out_dir / card_id
    superseded = supersede_sidecar(card_dir)
    try:
        result = run()
    except BaseException:
        restore_sidecar(card_dir, superseded)
        raise
    if succeeded(result):
        return result, superseded, False
    restore_sidecar(card_dir, superseded)
    return result, superseded, True
