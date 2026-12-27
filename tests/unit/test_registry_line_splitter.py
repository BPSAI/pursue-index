"""One line splitter (``\\n`` only) serves all three asset-bytes-registry readers.

JSON allows U+2028, U+2029, U+0085, a bare carriage return and other
separators raw inside a string, so a reader that splits on them cuts a row in
two. Each reader keeps its own error policy on top of the shared split.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from pursue_index.release.bytes_registry import parse_registry, registry_lines

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import _r2_registry  # noqa: E402
import registry_root as rr  # noqa: E402

# Raw inside a JSON string (strict JSON allows only these three; the other
# control characters must be escaped there).
IN_STRING = ["\u2028", "\u2029", "\x85"]


def _write(path: Path, rows: list[str]) -> Path:
    path.write_bytes(("\n".join(rows) + "\n").encode("utf-8"))
    return path


def test_registry_lines_splits_on_newline_only_and_numbers_physically():
    text = "a\u2028b\n\n  \nc\rd\n"
    assert list(registry_lines(text)) == [(1, "a\u2028b"), (4, "c\rd")]


@pytest.mark.parametrize("sep", IN_STRING, ids=[hex(ord(s)) for s in IN_STRING])
def test_raw_separator_in_value_reads_identically_through_all_three(tmp_path, sep):
    row = json.dumps({"card_id": "c1", "note": "a@@b"}, ensure_ascii=False).replace("@@", sep)
    path = _write(tmp_path / "r.jsonl", [row, row.replace("c1", "c2")])
    expected = [{"card_id": "c1", "note": f"a{sep}b"}, {"card_id": "c2", "note": f"a{sep}b"}]
    assert parse_registry(path) == (expected, None)
    assert rr.read_registry_rows(path) == expected
    assert _r2_registry.load_registry_rows(path) == expected


def test_bare_carriage_return_between_tokens_does_not_split_a_row(tmp_path):
    # A bare \r is JSON whitespace, so this is one valid row on one physical line.
    row = '{"card_id": "c1",\r"note": "x"}'
    path = _write(tmp_path / "r.jsonl", [row, row.replace("c1", "c2")])
    expected = [{"card_id": "c1", "note": "x"}, {"card_id": "c2", "note": "x"}]
    assert parse_registry(path) == (expected, None)
    assert rr.read_registry_rows(path) == expected
    assert _r2_registry.load_registry_rows(path) == expected


def test_registry_root_bad_line_raises_with_non_blank_row_number(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text('{"card_id": "a"}\n\n\n{not json\n', encoding="utf-8")
    with pytest.raises(ValueError, match="row 2 is not valid JSON"):
        rr.read_registry_rows(path)


def test_r2_registry_skips_bad_lines_and_rows_without_card_id(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text('{"card_id": "a"}\n{not json\n\n{"x": 1}\n{"card_id": "b"}\n', encoding="utf-8")
    assert _r2_registry.load_registry_rows(path) == [{"card_id": "a"}, {"card_id": "b"}]


def test_parse_registry_bad_line_reports_physical_line_number(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text('{"card_id": "a"}\n\n{not json\n', encoding="utf-8")
    rows, problem = parse_registry(path)
    assert rows is None and problem.startswith("line 3 is not valid JSON")
    path.write_text('{"card_id": "a"}\n[1]\n', encoding="utf-8")
    assert parse_registry(path) == (None, "line 2 is not a JSON object")


def test_scripts_use_the_one_helper():
    for name in ("registry_root.py", "_r2_registry.py"):
        src = (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "splitlines()" not in src
        assert "registry_lines" in src
    spec = importlib.util.spec_from_file_location("x", REPO_ROOT / "scripts" / "_registry_lines.py")
    assert spec is not None
