"""Per-card retry-failure ledger for the poll lane's archive retry.

``data/r2-archive-retry-failures.json`` (on ``verify/registry``) maps card_id to the
count of consecutive failed retries. Missing file = empty ledger; a malformed one
raises ``LedgerError`` (callers print ``ERROR`` and exit 2). Written sorted, with a
trailing newline.
"""

from __future__ import annotations

import json
from pathlib import Path


class LedgerError(Exception):
    """The ledger file is unreadable or not ``{card_id: non-negative int}``."""


def load_ledger(path: Path | None) -> dict[str, int]:
    if path is None or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise LedgerError(
            f"malformed ledger {path}: not readable JSON ({type(exc).__name__}); "
            "fix: repair the file or delete it to reset the counts; no bypass flag"
        ) from exc
    bad = not isinstance(data, dict) or any(
        type(v) is not int or v < 0 for v in data.values()
    )
    if bad:
        raise LedgerError(
            f"malformed ledger {path}: must be an object of card_id -> non-negative integer; "
            "fix: repair the file or delete it to reset the counts; no bypass flag"
        )
    return data


def save_ledger(path: Path, ledger: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, sort_keys=True, indent=2) + "\n")


def record_pass(
    ledger: dict[str, int], worklist: list[str], still_missing: set[str]
) -> tuple[dict[str, int], int, int]:
    """``(new ledger, failed, recovered)``; cards off the worklist are untouched."""
    out = dict(ledger)
    failed = recovered = 0
    for cid in dict.fromkeys(worklist):
        if cid in still_missing:
            out[cid] = out.get(cid, 0) + 1
            failed += 1
        else:
            recovered += 1
            out.pop(cid, None)
    return out, failed, recovered


def _escape(value: str) -> str:
    for ch, rep in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), (":", "%3A"), (",", "%2C")):
        value = value.replace(ch, rep)
    return value


def warning_line(card_id: str, count: int) -> str:
    """A ``::warning::`` workflow command naming only the (escaped) card_id and count."""
    return f"::warning::r2 archive retry quarantined card {_escape(card_id)} after {count} failed retries"
