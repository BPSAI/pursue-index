"""Per-card retry-failure ledger for the poll lane's archive retry.

``data/r2-archive-retry-failures.json`` (on ``verify/registry``) maps card_id to
``{"count": N, "asset_url": "<url>"}``: N consecutive failed retries of that card's
asset, as of the URL it had when last charged. An entry whose ``asset_url`` differs
from the card's current one counts as 0 (a replaced asset is retried; the next charge
resets the entry). Only cards the archive run tried and failed are charged: record mode
reads the run's ``--failed-out`` file (``{"failed": [card_id, ...]}``) as ``--failed-in``;
no such file means the run processed no cards and the ledger is left alone. Missing
ledger file = empty ledger; a malformed ledger or failed-in file raises ``LedgerError``
(callers print ``ERROR`` and exit 2). Written sorted, with a trailing newline.
"""

from __future__ import annotations

import json
from pathlib import Path


class LedgerError(Exception):
    """The ledger or failed-in file is unreadable or not the documented shape."""


Ledger = dict[str, dict[str, object]]
_FIX = "fix: repair the file or delete it to reset the counts; no bypass flag"


def _valid_entry(v: object) -> bool:
    return (
        isinstance(v, dict) and set(v) == {"count", "asset_url"}
        and type(v["count"]) is int and v["count"] >= 0 and isinstance(v["asset_url"], str)
    )


def load_ledger(path: Path | None) -> Ledger:
    if path is None or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise LedgerError(
            f"malformed ledger {path}: not readable JSON ({type(exc).__name__}); {_FIX}"
        ) from exc
    if not isinstance(data, dict) or not all(_valid_entry(v) for v in data.values()):
        raise LedgerError(
            f"malformed ledger {path}: must be an object of card_id -> "
            f'{{"count": non-negative integer, "asset_url": string}}; {_FIX}'
        )
    return data


def load_failed(path: Path) -> list[str] | None:
    """The card_ids in a ``--failed-out`` file; ``None`` when the file is absent."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise LedgerError(
            f"malformed failed-in file {path}: not readable JSON ({type(exc).__name__}); "
            "fix: rerun the archive step or delete the file; no bypass flag"
        ) from exc
    failed = data.get("failed") if isinstance(data, dict) else None
    if not isinstance(failed, list) or not all(isinstance(i, str) for i in failed):
        raise LedgerError(
            f'malformed failed-in file {path}: must be {{"failed": [card_id, ...]}}; '
            "fix: rerun the archive step or delete the file; no bypass flag"
        )
    return failed


def save_ledger(path: Path, ledger: Ledger) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, sort_keys=True, indent=2) + "\n")


def effective_count(ledger: Ledger, card_id: str, asset_url: str | None) -> int:
    """The entry's count, or 0 when it is for a different asset URL."""
    entry = ledger.get(card_id)
    return int(entry["count"]) if entry and entry["asset_url"] == asset_url else 0  # type: ignore[call-overload]


def record_pass(
    ledger: Ledger, worklist: list[str], failed: set[str],
    urls: dict[str, str | None], covered: set[str],
) -> tuple[Ledger, int, int, int]:
    """``(new ledger, failed, recovered, dropped)``.

    ``urls`` maps each manifest card to its current asset URL; ``covered`` is the set of
    manifest cards that now have a row for it. A charged card is a worklist card in
    ``failed`` that is in the manifest and still lacks a row; other worklist cards keep
    their entry. A covered card loses its entry whether or not it was on the worklist;
    a worklist card gone from the manifest is dropped.
    """
    out = dict(ledger)
    n_failed = recovered = dropped = 0
    for cid in dict.fromkeys(worklist):
        if cid not in urls:
            dropped += 1
            out.pop(cid, None)
        elif cid in covered:
            recovered += 1
        elif cid in failed:
            out[cid] = {"count": effective_count(ledger, cid, urls[cid]) + 1, "asset_url": urls[cid]}
            n_failed += 1
    for cid in [c for c in out if c in covered]:
        del out[cid]
    return out, n_failed, recovered, dropped


def _escape(value: str) -> str:
    for ch, rep in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), (":", "%3A"), (",", "%2C")):
        value = value.replace(ch, rep)
    return value


def warning_line(card_id: str, count: int) -> str:
    """A ``::warning::`` workflow command naming only the (escaped) card_id and count."""
    return f"::warning::r2 archive retry quarantined card {_escape(card_id)} after {count} failed retries"
