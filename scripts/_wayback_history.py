"""History persistence and run-summary formatting for ``wayback_save``."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from _wayback_annotations import escape_command as esc


def load_history(path: Path) -> dict[str, datetime]:
    """Load the wayback save history. Returns ``{}`` if missing OR corrupt.

    A crashed prior run could leave a half-written JSON file behind
    (M1 makes that path atomic, but pre-existing corrupt files still
    need to be tolerated). We emit a GH Actions ``::warning::`` so the
    operator sees the recovery and exit 0 from an empty history.
    """
    if not path.exists():
        return {}
    try:
        raw: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(
            f"::warning::wayback-save: history file at {esc(path)} is unreadable "
            f"({esc(exc)}); starting from an empty history"
        )
        return {}
    out: dict[str, datetime] = {}
    for url, iso in raw.items():
        out[url] = datetime.fromisoformat(iso)
    return out


def save_history(path: Path, history: dict[str, datetime]) -> None:
    """Persist the history as ISO-8601 strings.

    Write-temp-then-rename so a partial write can't corrupt the
    on-disk file. ``Path.replace`` is atomic on POSIX
    (and on Windows since 3.3 via ``MoveFileExW(REPLACE_EXISTING)``).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized: dict[str, str] = {
        url: ts.astimezone(UTC).isoformat() for url, ts in history.items()
    }
    body = json.dumps(serialized, indent=2, sort_keys=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(body, encoding="utf-8")
    tmp.replace(path)


def format_summary(attempted: int, accepted: int, statuses: Counter[int]) -> str:
    """One-line run totals: attempted, accepted, status 0, other (per code)."""
    zero = statuses.get(0, 0)
    other = {c: n for c, n in statuses.items() if c not in (0, 200)}
    other_total = sum(other.values())
    detail = ""
    if other:
        parts = ", ".join(f"{c}: {n}" for c, n in sorted(other.items()))
        detail = f" ({parts})"
    return (
        f"[wayback-save] summary: {attempted} attempted; {accepted} accepted; "
        f"{zero} status 0 (network error/timeout); {other_total} other{detail}"
    )
