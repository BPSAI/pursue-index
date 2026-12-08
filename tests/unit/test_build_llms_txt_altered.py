"""The llms.txt Altered line states its reviewed scope, computed from data."""

from __future__ import annotations

import json

from pursue_index.geo.llms import altered_index_line, sync_altered_line

from test_build_llms_txt_finds import _root, _run, _index  # noqa: E402

_HISTORY = {f"{i:016x}": [{"byte_sha256": "a"}, {"byte_sha256": "b"}] for i in range(5)}
_VERDICTS = {
    f"{0:016x}": {"category": "re_processing"},
    f"{1:016x}": {"category": "procedural_correction"},
    f"{2:016x}": {"category": "re_processing"},
}


def test_line_states_reviewed_scope_and_unreviewed_remainder():
    line = altered_index_line(_HISTORY, _VERDICTS)
    assert "0 content edits among the 3 reviewed" in line
    assert "2 not yet reviewed" in line
    assert "Operator review confirmed 0 content edits;" not in line
    assert line.startswith("- [Altered](https://pursueindex.com/altered): ")


def test_content_changes_are_counted_not_hardcoded():
    verdicts = {**_VERDICTS, f"{3:016x}": {"category": "content_change"}}
    line = altered_index_line(_HISTORY, verdicts)
    assert "1 content edit among the 4 reviewed" in line


def test_verdicts_for_cards_without_history_are_ignored():
    verdicts = {**_VERDICTS, "f" * 16: {"category": "content_change"}}
    assert "0 content edits among the 3 reviewed" in altered_index_line(_HISTORY, verdicts)


def test_fully_reviewed_omits_remainder():
    verdicts = {k: {"category": "re_processing"} for k in _HISTORY}
    assert "not yet reviewed" not in altered_index_line(_HISTORY, verdicts)


def test_sync_replaces_only_the_altered_bullet_and_is_idempotent():
    doc = "intro\n- [Altered](https://pursueindex.com/altered): old text.\n- [Next](x): y\n"
    once = sync_altered_line(doc, _HISTORY, _VERDICTS)
    assert "old text" not in once
    assert once.endswith("- [Next](x): y\n")
    assert sync_altered_line(once, _HISTORY, _VERDICTS) == once


def test_sync_without_an_altered_bullet_is_a_no_op():
    assert sync_altered_line("no bullet\n", _HISTORY, _VERDICTS) == "no bullet\n"


def test_generator_regenerates_the_line_from_data_and_check_sees_drift(tmp_path):
    root = _root(tmp_path)
    data = root / "web" / "src" / "data"
    data.mkdir(parents=True)
    (data / "byte-history.json").write_text(json.dumps(_HISTORY), encoding="utf-8")
    bundle = {"verdicts": _VERDICTS}
    (data / "verdict-bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
    idx = root / "web" / "public" / "llms.txt"
    idx.write_text(
        "# pursue-index\n\n## Meta\n\n- [Altered](https://pursueindex.com/altered): old.\n\n"
        "## Cards\n\nstale\n\n## Finds\n\n- stale\n",
        encoding="utf-8",
    )
    assert _run(root).returncode == 0
    assert "0 content edits among the 3 reviewed" in _index(root)
    assert _run(root, "--check").returncode == 0

    bundle["verdicts"][f"{3:016x}"] = {"category": "content_change"}
    (data / "verdict-bundle.json").write_text(json.dumps(bundle), encoding="utf-8")
    assert _run(root, "--check").returncode == 1
