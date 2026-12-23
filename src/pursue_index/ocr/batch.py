"""A whole OCR run: the check before its first card, the cards, and which failed."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from pathlib import Path

from pursue_index import get_logger
from pursue_index.config.credentials import anthropic_client_kwargs
from pursue_index.ocr.budget import PAID_ENGINES, OcrBudget
from pursue_index.ocr.card_meta import failure_reason
from pursue_index.page_pool import PagePool
from pursue_index.scrape.types import CardMetadata

log = get_logger(__name__)


class OcrBatchError(RuntimeError):
    """Some cards failed; every other card was still processed.

    ``failed`` maps each failed card_id to the reason. Their previous
    ``pages.jsonl`` files are kept.
    """

    def __init__(self, failed: dict[str, str]) -> None:
        self.failed = dict(failed)
        lines = "".join(f"\n  {card_id}: {why}" for card_id, why in self.failed.items())
        super().__init__(f"{len(self.failed)} card(s) failed OCR:{lines}")


def require_credentials(engine: str) -> None:
    """Raise ``MissingAnthropicCredentialError`` if ``engine`` calls the API and
    neither a named profile nor a key is set."""
    if engine in PAID_ENGINES:
        anthropic_client_kwargs()


def _card_error(out_dir: Path, run: Callable[[], bool]) -> str | None:
    """Run one card; return why it failed, or ``None`` if it succeeded or was
    skipped. ``run`` returns whether it wrote a new ``meta.json`` to ``out_dir``."""
    try:
        return failure_reason(out_dir) if run() else None
    except Exception as exc:
        log.exception("ocr.card_error", card_id=out_dir.name)
        return f"{type(exc).__name__}: {exc}"


async def run_cards(
    cards: Sequence[CardMetadata],
    run: Callable[[CardMetadata], bool],
    out_dir_for: Callable[[CardMetadata], Path],
    concurrency: int,
    pool: PagePool | None,
    budget: OcrBudget | None = None,
) -> dict[str, str]:
    """Run every card in a thread, ``concurrency`` at a time, then close ``pool``.

    Returns ``card_id -> reason`` for the cards that failed; a failure does not
    stop the others.
    """
    sem = asyncio.Semaphore(concurrency)
    failed: dict[str, str] = {}

    async def bounded(card: CardMetadata) -> None:
        async with sem:
            error = await asyncio.to_thread(_card_error, out_dir_for(card), lambda: run(card))
        if error is not None:
            failed[card.card_id] = error

    try:
        await asyncio.gather(*(bounded(c) for c in cards))
    except (asyncio.CancelledError, KeyboardInterrupt):
        # Cancelling a card does not end its thread, which would go on
        # submitting pages. Pages in flight still finish, and the API-backed
        # ones are cached, so the next run does not pay for them again. A page
        # still waiting for room under the cost cap is not sent.
        if budget is not None:
            budget.stop()
        if pool is not None:
            pool.stop()
            log.warning("ocr.interrupted")
        raise
    if pool is not None:
        pool.close()
    return failed
