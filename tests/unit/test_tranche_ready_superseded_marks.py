"""Two earlier tranche records are marked superseded by the record that replaced them.

The contract keeps a record append-only except for this one transition: the
older record takes ``status: superseded`` (with no stop reasons, as the schema
requires) and the newer record names it in ``supersedes`` as
``replaced-by-newer``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pursue_index.tranche_ready.schema import load_schema, validate

RECORD_DIR = Path(__file__).resolve().parents[2] / "data" / "tranche-ready"
NEWER = "d003b03368b9"
OLDER = {"38774ae94b32": 399, "6f4344145f84": 401}


def _record(sha12: str) -> dict:
    return json.loads((RECORD_DIR / f"{sha12}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("sha12", sorted(OLDER))
def test_older_record_is_superseded_and_valid(sha12: str) -> None:
    record = _record(sha12)
    assert record["status"] == "superseded"
    assert record["stop_reasons"] == []
    assert validate(record, load_schema()) == []


def test_newer_record_lists_both_as_replaced_by_newer() -> None:
    record = _record(NEWER)
    listed = {e["tranche_sha12"]: e for e in record["supersedes"]}
    assert set(listed) == set(OLDER)
    for sha12, issue in OLDER.items():
        assert listed[sha12]["reason"] == "replaced-by-newer"
        assert listed[sha12]["issue"] == issue
        assert listed[sha12]["tranche_sha256"] == _record(sha12)["tranche_sha256"]
    assert record["status"] != "superseded"
    assert validate(record, load_schema()) == []
