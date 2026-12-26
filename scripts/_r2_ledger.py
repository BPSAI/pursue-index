"""Per-card retry-failure ledger for the poll lane's archive retry.

``data/r2-archive-retry-failures.json`` (on ``verify/registry``) maps card_id to
``{"count": N, "asset_url": "<url>", "last_charged": "<UTC ISO-8601>"}``: N consecutive
failed retries of that card's asset, as of the URL it had when last charged, and when
record mode last charged it. An entry without a parseable ``last_charged`` is malformed.
An entry whose ``asset_url`` differs from the card's current one counts as 0 (a replaced
asset is retried; the next charge resets the entry). A ``last_charged`` in the future of
``--now`` (clock skew, a hand edit) counts as due, with one warning naming the card. Only cards the archive run tried and
failed are charged: record mode reads the run's ``--failed-out`` file
(``{"failed": [card_id, ...]}``) as ``--failed-in``; no such file means the run processed
no cards and the ledger is left alone. A host that is not on the approved list is never
charged (it is not in that file; the run fails until the host is approved).

Probation: a quarantined card whose ``last_charged`` is 24 hours or more before the
listing's ``--now`` is due. The listing puts it back on the worklist and names it in the
``--probation-out`` file; the archive run's ``--probation`` marks those cards so their
failure charges the card again (refreshing ``last_charged``) without failing the run.

Missing ledger file = empty ledger; a malformed ledger, failed-in or probation file raises
``LedgerError`` (callers print ``ERROR`` and exit 2). Written sorted, with a trailing newline.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROBATION_AFTER = timedelta(hours=24)


class LedgerError(Exception):
    """The ledger or failed-in file is unreadable or not the documented shape."""


Ledger = dict[str, dict[str, object]]
_FIX = "fix: repair the file or delete it to reset the counts; no bypass flag"


def parse_time(value: object) -> datetime | None:
    """A UTC-aware datetime from an ISO-8601 string (naive reads as UTC), else ``None``."""
    try:
        when = datetime.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def now_arg(text: str | None = None) -> datetime:
    """``--now``: the ISO-8601 time given, else the real UTC time (argparse type; tests inject it)."""
    if text is None:
        return datetime.now(UTC)
    when = parse_time(text)
    if when is None:
        raise argparse.ArgumentTypeError(f"not an ISO-8601 time: {text!r}")
    return when


def _valid_entry(v: object) -> bool:
    return (
        isinstance(v, dict) and set(v) == {"count", "asset_url", "last_charged"}
        and type(v["count"]) is int and v["count"] >= 0 and isinstance(v["asset_url"], str)
        and parse_time(v["last_charged"]) is not None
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
            f'{{"count": non-negative integer, "asset_url": string, "last_charged": ISO-8601 time}}; {_FIX}'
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
    urls: dict[str, str | None], covered: set[str], now: datetime,
) -> tuple[Ledger, int, int, int]:
    """``(new ledger, failed, recovered, dropped)``.

    ``urls`` maps each manifest card to its current asset URL; ``covered`` is the set of
    manifest cards that now have a row for it. A charged card is a worklist card in
    ``failed`` that is in the manifest and still lacks a row; other worklist cards keep
    their entry. A covered card loses its entry whether or not it was on the worklist;
    a worklist card gone from the manifest is dropped. A charge stamps ``last_charged`` ``now``.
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
            out[cid] = {
                "count": effective_count(ledger, cid, urls[cid]) + 1, "asset_url": urls[cid],
                "last_charged": now.astimezone(UTC).isoformat(),
            }
            n_failed += 1
    for cid in [c for c in out if c in covered]:
        del out[cid]
    return out, n_failed, recovered, dropped


def split_held(
    ledger: Ledger, ids: list[str], urls: dict[str, str | None], after: int, now: datetime,
) -> tuple[list[str], list[str]]:
    """``(held, due)`` of the missing ``ids``: held cards (count at ``after`` for the current
    asset URL) still off the worklist, and held cards charged 24 h or more before ``now``."""
    held = [i for i in ids if effective_count(ledger, i, urls.get(i)) >= after]
    due = []
    for i in held:
        age = now - parse_time(ledger[i]["last_charged"])  # type: ignore[operator]
        if age < timedelta(0):  # clock skew or a hand edit: never leave a card quarantined forever
            print(
                f"::warning::r2 archive ledger last_charged for card {_escape(i)} is in the future; "
                "treating it as due", file=sys.stderr,
            )
        if age >= PROBATION_AFTER or age < timedelta(0):
            due.append(i)
    return [i for i in held if i not in due], due


def load_probation(path: Path) -> frozenset[str]:
    """The card_ids in a ``--probation-out`` file (one per line); raises ``LedgerError``."""
    try:
        return frozenset(ln.strip() for ln in path.read_text().splitlines() if ln.strip())
    except (OSError, ValueError) as exc:
        raise LedgerError(
            f"cannot read probation file {path}: {type(exc).__name__}; "
            "fix: rerun the listing step that writes it; no bypass flag"
        ) from exc


def add_probation_arg(parser: argparse.ArgumentParser) -> None:
    """``--probation PATH``: the listing's due cards; their failure is charged, not fatal.

    The file is read after argument parsing (``load_probation``), never in a ``type=`` callback.
    """
    parser.add_argument(
        "--probation", type=Path, default=None, metavar="PATH",
        help="Cards (one per line, from the listing's --probation-out) retried after "
        "quarantine: a failure is charged again and warned, and does not fail a scoped run. "
        "Needs --worklist or --tranche; refused with --full-hash.",
    )


def _escape(value: str) -> str:
    for ch, rep in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), (":", "%3A"), (",", "%2C")):
        value = value.replace(ch, rep)
    return value


def probation_warning_line(card_id: str) -> str:
    """A ``::warning::`` for a probation card that failed again; names only the escaped card_id."""
    return f"::warning::r2 archive probation retry failed for quarantined card {_escape(card_id)}"


def warning_line(card_id: str, count: int) -> str:
    """A ``::warning::`` workflow command naming only the (escaped) card_id and count."""
    return f"::warning::r2 archive retry quarantined card {_escape(card_id)} after {count} failed retries"
