"""Tests for the soft drafting-standard checks in the finds validator.

Each check has a known-good and a known-bad sample. A bad sample yields
a warning that names its rule number (`v2 <rule>`) and never changes
`ok`, `errors`, the result shape or the CLI exit code.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from pursue_index import finds_validator
from pursue_index.finds_v2_rules import PublishedText, load_published_text
from pursue_index.finds_validator import validate_finds_entry

_ROOT = Path(__file__).resolve().parent.parent.parent

_CARD = "aaaaaaaaaaaaaaaa"
_AUDIO = "bbbbbbbbbbbbbbbb"
_THIRD = "cccccccccccccccc"
_PAGE_TEXT = "The crew saw a bright\nobject  drifting past the window   at dusk."
_PUBLISHED = PublishedText(
    pages={
        _CARD: {1: _PAGE_TEXT, 2: "[[IMAGE-OBSERVATIONS\nA photograph of a hangar."},
        _AUDIO: {1: "Speaker A: roger, understand."},
        _THIRD: {1: "Plain page text."},
    },
    card_types={_CARD: "PDF", _AUDIO: "AUD", _THIRD: "PDF"},
)

_FRONT = f"""---
title: "Sample Entry"
summary: "A summary sentence longer than ten characters that explains the entry."
tags: ["sample"]
cards:
  - {_CARD}
published: 2026-05-12
---
"""
_CITES = (
    f'<Cite card="{_CARD}" page={{1}} q="bright" />\n'
    f'<Cite card="{_CARD}" page={{1}} q="object" />\n'
    f'<Cite card="{_THIRD}" page={{1}} q="Plain" />\n'
)
_METHOD = "\n## What we're not claiming\n\nNothing beyond the page text.\n"


def _entry(prose: str, cites: str = _CITES) -> str:
    return f"{_FRONT}\n## What the page says\n\n{prose}\n\n{cites}{_METHOD}"


def _v2(result: dict, rule: str) -> list[str]:
    return [w for w in result["warnings"] if f"v2 {rule}" in w]


def _run(text: str) -> dict:
    return validate_finds_entry(text, published=_PUBLISHED)


# --- 2.2 prose quotes -------------------------------------------------------


def test_quote_found_in_cited_text_passes_whitespace_collapsed() -> None:
    result = _run(_entry('The log says "a bright object drifting past the window at dusk" today.'))
    assert _v2(result, "2.2") == []


def test_quote_not_in_cited_text_warns_with_rule_number() -> None:
    result = _run(_entry('The log says "a dull green light hovering over the hangar" today.'))
    warns = _v2(result, "2.2")
    assert len(warns) == 1
    assert "dull green light" in warns[0]
    assert result["ok"] is True
    assert result["errors"] == []


def test_short_quote_is_not_checked() -> None:
    assert _v2(_run(_entry('It was "not on page" at all.')), "2.2") == []


def test_quote_in_uncited_card_text_warns() -> None:
    result = _run(_entry('It says "roger, understand" and "Speaker A: roger, understand."'))
    assert len(_v2(result, "2.2")) == 1


def test_quote_in_frontmatter_summary_is_checked() -> None:
    text = _entry("Body.").replace(
        "A summary sentence longer than ten characters that explains the entry.",
        'The log says "an unlisted phrase about lights" plainly.',
    )
    assert len(_v2(_run(text), "2.2")) == 1


def test_published_find_opt_out_skips_the_quote() -> None:
    prose = 'As before, <span data-published-find>"a dull green light hovering over the hangar"</span> stands.'
    assert _v2(_run(_entry(prose)), "2.2") == []


def test_each_spliced_passage_is_checked_separately() -> None:
    prose = 'It reads "a bright object drifting ... and then a dull green light hovering" here.'
    assert len(_v2(_run(_entry(prose)), "2.2")) == 1


def test_warning_names_the_line() -> None:
    text = _entry('The log says "a dull green light hovering over the hangar" today.')
    line = next(i for i, ln in enumerate(text.splitlines(), 1) if "dull green" in ln)
    assert f"line {line}" in _v2(_run(text), "2.2")[0]


# --- 2.3 vision-pass pages --------------------------------------------------


def test_cite_to_document_page_passes() -> None:
    assert _v2(_run(_entry("Body.")), "2.3") == []


def test_cite_to_vision_pass_page_warns() -> None:
    cites = _CITES + f'<Cite card="{_CARD}" page={{2}} q="hangar" />\n'
    result = _run(_entry("Body.", cites))
    warns = _v2(result, "2.3")
    assert len(warns) == 1
    assert _CARD in warns[0]
    assert result["ok"] is True


# --- 3.1 transcript status --------------------------------------------------

_AUDIO_CITES = _CITES + f'<Cite card="{_AUDIO}" page={{1}} q="roger" />\n'


def test_audio_entry_with_status_sentence_passes() -> None:
    prose = (
        "The audio card's text is a single automatic speech-to-text transcript that "
        "has not yet been checked against a second transcription."
    )
    assert _v2(_run(_entry(prose, _AUDIO_CITES)), "3.1") == []


def test_audio_entry_cross_checked_sentence_passes() -> None:
    prose = "The transcript was cross-checked against NASA's typed transcript."
    assert _v2(_run(_entry(prose, _AUDIO_CITES)), "3.1") == []


def test_audio_entry_without_status_sentence_warns() -> None:
    prose = "These tapes were transcribed by automated speech-to-text; the readings are careful."
    result = _run(_entry(prose, _AUDIO_CITES))
    assert len(_v2(result, "3.1")) == 1
    assert result["ok"] is True


def test_entry_without_audio_or_video_card_needs_no_status_sentence() -> None:
    assert _v2(_run(_entry("Body.")), "3.1") == []


def test_audio_card_listed_only_in_frontmatter_counts() -> None:
    text = _entry("Body.").replace(f"  - {_CARD}\n", f"  - {_CARD}\n  - {_AUDIO}\n")
    assert len(_v2(_run(text), "3.1")) == 1


# --- 4.3 handling patterns --------------------------------------------------


@pytest.mark.parametrize(
    "prose",
    [
        "Call (555) 123-4567 for details.",
        "Call 555-123-4567 for details.",
        "Call 555.123.4567 for details.",
        "Call +1 555 123 4567 for details.",
    ],
)
def test_phone_number_warns_without_echoing_it(prose: str) -> None:
    result = _run(_entry(prose))
    warns = _v2(result, "4.3")
    assert len(warns) == 1
    assert "123" not in warns[0]
    assert result["ok"] is True


@pytest.mark.parametrize(
    "prose",
    ["It was sent to 4120 Maple Street by mail.", "He lived at 17 N. Oak Ave. then."],
)
def test_street_address_warns(prose: str) -> None:
    assert len(_v2(_run(_entry(prose)), "4.3")) == 1


@pytest.mark.parametrize(
    "prose",
    ["AAP Person 4 John Smith signed it.", "AAP Person 12 (Jane Q. Public) signed it."],
)
def test_aap_person_followed_by_a_name_warns(prose: str) -> None:
    assert len(_v2(_run(_entry(prose)), "4.3")) == 1


@pytest.mark.parametrize(
    "prose",
    [
        "AAP Person 4 is described by role only.",
        "The memo is dated 2026-12-03 and runs 1947 to 1952 on page 120.",
        "Section 12 of the memo is not an address.",
    ],
)
def test_clean_prose_has_no_handling_warning(prose: str) -> None:
    assert _v2(_run(_entry(prose)), "4.3") == []


def test_handling_check_runs_without_published_text() -> None:
    result = validate_finds_entry(_entry("Call 555-123-4567."))
    assert len(_v2(result, "4.3")) == 1


# --- warn-only --------------------------------------------------------------


def test_bad_samples_leave_errors_and_shape_unchanged() -> None:
    clean = _run(_entry("Body."))
    bad = _run(
        _entry(
            'It says "a dull green light hovering over the hangar". Call 555-123-4567.',
            _AUDIO_CITES + f'<Cite card="{_CARD}" page={{2}} q="hangar" />\n',
        )
    )
    assert set(bad) == {"ok", "errors", "warnings", "stats"}
    assert set(bad["stats"]) == set(clean["stats"])
    assert bad["ok"] is True and bad["errors"] == []
    assert {r for r in ("2.2", "2.3", "3.1", "4.3") if _v2(bad, r)} == {"2.2", "2.3", "3.1", "4.3"}


def test_structural_failures_still_fail_alongside_new_warnings() -> None:
    result = _run("no frontmatter. Call 555-123-4567.")
    assert result["ok"] is False
    assert _v2(result, "4.3")


# --- loader -----------------------------------------------------------------


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_loader_reads_pages_and_card_types(tmp_path: Path) -> None:
    _write(
        tmp_path / "web" / "public" / "data" / "pages.json",
        f'[{{"card_id": "{_CARD}", "page": 3, "text": "Hello  world"}}]',
    )
    _write(
        tmp_path / "data" / "manifests" / "latest.json",
        f'{{"cards": [{{"card_id": "{_CARD}", "asset_type": "AUD"}}]}}',
    )
    published = load_published_text(tmp_path)
    assert published is not None
    assert published.pages[_CARD][3] == "Hello  world"
    assert published.card_types[_CARD] == "AUD"


def test_loader_skips_a_row_whose_text_is_not_a_string(tmp_path: Path) -> None:
    _write(
        tmp_path / "web" / "public" / "data" / "pages.json",
        f'[{{"card_id": "{_CARD}", "page": 1, "text": 42}},'
        f' {{"card_id": "{_CARD}", "page": 2, "text": null}},'
        f' {{"card_id": "{_CARD}", "page": 3, "text": "Kept text"}}]',
    )
    published = load_published_text(tmp_path)
    assert published is not None
    assert published.pages[_CARD] == {3: "Kept text"}


def test_loader_returns_none_when_data_is_absent(tmp_path: Path) -> None:
    assert load_published_text(tmp_path) is None


# --- CLI --------------------------------------------------------------------


def _bad_file(tmp_path: Path, name: str = "sample-entry.mdx") -> Path:
    path = tmp_path / name
    path.write_text(_entry("Call 555-123-4567 for details."))
    return path


def test_cli_exits_zero_and_prints_the_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["finds_validator", str(_bad_file(tmp_path))])
    assert finds_validator.main() == 0
    out = capsys.readouterr().out
    assert "PASS" in out
    assert "WARN: v2 4.3" in out


def test_cli_exit_code_is_unchanged_for_a_structural_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "broken-entry.mdx"
    path.write_text("no frontmatter. Call 555-123-4567.")
    monkeypatch.setattr(sys, "argv", ["finds_validator", str(path)])
    assert finds_validator.main() == 1
    assert "WARN: v2 4.3" in capsys.readouterr().out


def test_cli_reads_published_text_once_per_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Path] = []

    def fake_loader(root: Path) -> PublishedText:
        calls.append(root)
        return _PUBLISHED

    monkeypatch.setattr(finds_validator, "load_published_text", fake_loader)
    paths = [str(_bad_file(tmp_path, "one-entry.mdx")), str(_bad_file(tmp_path, "two-entry.mdx"))]
    monkeypatch.setattr(sys, "argv", ["finds_validator", *paths])
    finds_validator.main()
    assert len(calls) == 1


def _multi_rule_file(tmp_path: Path) -> Path:
    cites = (
        _CITES
        + f'<Cite card="{_CARD}" page={{2}} q="hangar" />\n'
        + f'<Cite card="{_AUDIO}" page={{1}} q="roger" />\n'
    )
    path = tmp_path / "multi-entry.mdx"
    path.write_text(_entry('He wrote "an invented sentence that is nowhere in the cards".', cites))
    return path


def test_cli_rules_2_2_2_3_and_3_1_warn_together_and_exit_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(finds_validator, "load_published_text", lambda root: _PUBLISHED)
    monkeypatch.setattr(sys, "argv", ["finds_validator", str(_multi_rule_file(tmp_path))])
    code = finds_validator.main()
    out = capsys.readouterr().out
    assert "WARN: v2 2.2" in out
    assert "WARN: v2 2.3" in out
    assert "WARN: v2 3.1" in out
    assert "PASS" in out
    assert code == 0


def test_cli_a_raising_check_is_skipped_with_one_warning_and_exit_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(text: str, published: PublishedText) -> list[str]:
        raise RuntimeError("check bug")

    monkeypatch.setattr("pursue_index.finds_v2_rules._image_page_warnings", boom)
    monkeypatch.setattr(finds_validator, "load_published_text", lambda root: _PUBLISHED)
    monkeypatch.setattr(sys, "argv", ["finds_validator", str(_multi_rule_file(tmp_path))])
    code = finds_validator.main()
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.count("WARN: v2: check skipped (RuntimeError)") == 1
    assert "Traceback" not in captured.out + captured.err
    assert "WARN: v2 2.2" in captured.out
    assert "WARN: v2 3.1" in captured.out


def test_cli_module_run_exits_zero_on_a_bad_sample(tmp_path: Path) -> None:
    env = {**os.environ, "PYTHONPATH": str(_ROOT / "src"), "PURSUE_REPO_ROOT": str(_ROOT)}
    proc = subprocess.run(
        [sys.executable, "-m", "pursue_index.finds_validator", str(_bad_file(tmp_path))],
        capture_output=True,
        text=True,
        env=env,
        cwd=_ROOT,
        timeout=120,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "WARN: v2 4.3" in proc.stdout
