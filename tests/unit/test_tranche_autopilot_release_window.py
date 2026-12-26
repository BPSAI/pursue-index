"""The release-window evidence the tranche diff writes is understood by the autopilot's reader."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pursue_index.tranche_autopilot.eligibility import ReceiptError, assess
from tests.support.autopilot_fakes import SHA, receipt

_ROW = {"card_id": "0123456789abcdef", "field": "release_date", "raw": "12/11/26",
        "value": "12/11/2026", "evidence": "release-window"}
_WINDOW = {"lower": 2026, "upper": 2026, "source": "bounds"}


def _with_window(rows: list, count: int | None = None) -> dict:
    doc = receipt(release_window=dict(_WINDOW), release_window_rows=rows)
    doc["summary"]["release_window_resolved"] = len(rows) if count is None else count
    return doc


def test_release_window_receipt_is_read_not_refused() -> None:
    verdict = assess(_with_window([_ROW]), SHA)
    assert verdict.summary["release_window_resolved"] == 1


def test_release_window_resolutions_are_not_silently_eligible() -> None:
    assert assess(_with_window([_ROW]), SHA).verdict == "ineligible"


def test_release_window_rows_must_agree_with_their_count() -> None:
    with pytest.raises(ReceiptError, match="disagrees"):
        assess(_with_window([_ROW], count=2), SHA)


def test_release_window_rows_without_a_count_are_refused() -> None:
    doc = receipt(release_window=dict(_WINDOW), release_window_rows=[_ROW])
    with pytest.raises(ReceiptError, match="no summary count"):
        assess(doc, SHA)


def test_a_committed_release_window_receipt_is_read() -> None:
    path = Path("data/tranche-diffs/tranche-diff-d003b03368b9.json")
    doc = json.loads(path.read_text())
    assess(doc, doc["tranche_sha256"])
