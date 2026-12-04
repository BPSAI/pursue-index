"""Warn-only list of byte-history changes that nothing covers yet.

Reads ``web/src/data/byte-history.json`` (card_id -> entries, newest first) and lists
each consecutive ``(card_id, pre sha, post sha)`` with pre != post that has neither an
exact ``/altered`` verdict nor a ``resave-content-verified`` disposition: the same
two sources, loaded the same way, and the same coverage rule as the daily drift gate
(``drift_outcome`` in ``_r2_run_state.py``).

One line per uncovered pair, then a summary line. Always exits 0 when the inputs
read; exits 2, with a message on stderr, when one cannot be read. Writes nothing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _r2_verdict_bundle import VerdictBundleError, load_verdicts  # noqa: E402

from pursue_index.byte_dispositions import (  # noqa: E402
    RESAVE_CONTENT_VERIFIED,
    ByteDispositionError,
    load_byte_change_dispositions,
)

DEFAULT_BYTE_HISTORY = _REPO_ROOT / "web" / "src" / "data" / "byte-history.json"
DEFAULT_DISPOSITIONS = _REPO_ROOT / "data" / "byte-change-dispositions.jsonl"
DEFAULT_VERDICT_BUNDLE = _REPO_ROOT / "web" / "src" / "data" / "verdict-bundle.json"


class InputError(Exception):
    """An input file could not be read."""


def load_history(path: Path) -> dict[str, list[dict]]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise InputError(f"byte history {path} is unreadable: {exc}") from exc
    if not isinstance(data, dict) or not all(isinstance(v, list) for v in data.values()):
        raise InputError(f"byte history {path} is not a card_id -> entries object")
    return data


def changes(history: dict[str, list[dict]]):
    """Each ``(card_id, pre, post)`` where consecutive entries differ; entries are newest first."""
    for card_id in sorted(history):
        entries = history[card_id]
        for newer, older in zip(entries, entries[1:]):
            pre, post = older.get("byte_sha256"), newer.get("byte_sha256")
            if not isinstance(pre, str) or not isinstance(post, str):
                raise InputError(f"byte history entry for {card_id} lacks byte_sha256")
            if pre != post:
                yield card_id, pre, post


def uncovered(history, dispositions, verdicts) -> list[tuple[str, str, str]]:
    out = []
    for card_id, pre, post in changes(history):
        disp = dispositions.get((card_id, post))
        if disp is not None and disp.disposition == RESAVE_CONTENT_VERIFIED:
            continue
        if (card_id, pre, post) in verdicts:
            continue
        out.append((card_id, pre, post))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--byte-history", type=Path, default=DEFAULT_BYTE_HISTORY)
    parser.add_argument("--verdict-bundle", type=Path, default=DEFAULT_VERDICT_BUNDLE)
    parser.add_argument("--dispositions", type=Path, default=DEFAULT_DISPOSITIONS)
    args = parser.parse_args(argv)
    try:
        history = load_history(args.byte_history)
        verdicts = load_verdicts(args.verdict_bundle)
        dispositions = load_byte_change_dispositions(args.dispositions)
        pairs = uncovered(history, dispositions, verdicts)
    except (InputError, VerdictBundleError, ByteDispositionError, OSError, ValueError) as exc:
        print(f"check_byte_history_verdicts: {exc}", file=sys.stderr)
        return 2
    for card_id, pre, post in pairs:
        print(f"NOTICE unverdicted byte change: {card_id} {pre} {post}")
    print(f"byte-history verdict notice: {len(pairs)} uncovered pair(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
