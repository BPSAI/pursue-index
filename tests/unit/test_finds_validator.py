"""Unit tests for pursue_index.finds_validator.

The validator is the structural-AC gate the autonomous-finds-pipeline
plan calls "structural validation" — frontmatter completeness, citation
density, methodology block presence. It runs on every PR touching
web/src/content/finds/** (whether human-written or bot-opened) and
catches the obvious failure modes before editorial review.

It does NOT enforce voice, style, or novelty — those are the writer
agent's job and the pipeline's pre-filter job, respectively. The
validator is the bottom-of-the-stack baseline that any draft must pass.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pursue_index.finds_validator import check_finds_overlap, validate_finds_entry

_VALID_FRONTMATTER = """---
title: "Sample Entry"
subtitle: "A short subtitle"
summary: "A summary sentence longer than ten characters that explains the entry."
tags: ["fbi", "1947"]
cards:
  - bcf2e688dfbc220d
  - b246c782b16be168
published: 2026-05-12
updated: 2026-05-12
---
"""

_VALID_BODY = """
import Cite from "../../components/Cite.astro";

## What the document is

Body content here. <Cite card="bcf2e688dfbc220d" page={70} q="purporting" />

More content. <Cite card="b246c782b16be168" page={68} q="hexagonal" />

## Why this card is in this archive

Closing methodology paragraph. <Cite card="bcf2e688dfbc220d" page={70} q="conducted" />
"""


def _valid_entry(body_extra: str = "") -> str:
    return _VALID_FRONTMATTER + _VALID_BODY + body_extra


# --- Smoke + happy path ---


def test_valid_entry_passes() -> None:
    result = validate_finds_entry(_valid_entry())
    assert result["ok"], f"valid entry failed: {result['errors']}"
    assert result["errors"] == []


# --- Frontmatter completeness ---


def test_missing_frontmatter_fails() -> None:
    result = validate_finds_entry("no frontmatter here\n## body\n<Cite card='abc' />\n")
    assert not result["ok"]
    assert any("frontmatter" in e.lower() for e in result["errors"])


def test_missing_required_field_fails() -> None:
    # Drop `cards:` — every entry must declare which cards it cites
    bad = _VALID_FRONTMATTER.replace(
        "cards:\n  - bcf2e688dfbc220d\n  - b246c782b16be168\n",
        "",
    ) + _VALID_BODY
    result = validate_finds_entry(bad)
    assert not result["ok"]
    assert any("cards" in e.lower() for e in result["errors"])


def test_missing_title_fails() -> None:
    bad = _VALID_FRONTMATTER.replace(
        'title: "Sample Entry"\n',
        "",
    ) + _VALID_BODY
    result = validate_finds_entry(bad)
    assert not result["ok"]
    assert any("title" in e.lower() for e in result["errors"])


def test_missing_summary_fails() -> None:
    bad = _VALID_FRONTMATTER.replace(
        'summary: "A summary sentence longer than ten characters that explains the entry."\n',
        "",
    ) + _VALID_BODY
    result = validate_finds_entry(bad)
    assert not result["ok"]
    assert any("summary" in e.lower() for e in result["errors"])


# --- Citation density (≥3 verbatim citations) ---


def test_too_few_citations_fails() -> None:
    # Two citations only, not three
    body_with_two = """
import Cite from "../../components/Cite.astro";

## What the document is

<Cite card="bcf2e688dfbc220d" page={70} q="x" />

<Cite card="b246c782b16be168" page={68} q="y" />

## Why this card is in this archive

Closing paragraph.
"""
    result = validate_finds_entry(_VALID_FRONTMATTER + body_with_two)
    assert not result["ok"]
    assert any("cite" in e.lower() or "citation" in e.lower() for e in result["errors"])


def test_three_citations_passes() -> None:
    result = validate_finds_entry(_valid_entry())
    assert result["ok"]
    # And we count them
    assert result["stats"]["citation_count"] >= 3


def test_citation_count_excludes_import_line() -> None:
    """`import Cite from "..."` mentions Cite but is not a citation."""
    result = validate_finds_entry(_valid_entry())
    # Three actual <Cite ...> tags in _VALID_BODY
    assert result["stats"]["citation_count"] == 3


# --- Methodology / abstention block present ---


def test_no_methodology_section_fails() -> None:
    body_no_methodology = """
import Cite from "../../components/Cite.astro";

## Just the surface

Some prose. <Cite card="x" page={1} q="a" /> <Cite card="x" page={1} q="b" /> <Cite card="x" page={1} q="c" />
"""
    result = validate_finds_entry(_VALID_FRONTMATTER + body_no_methodology)
    assert not result["ok"]
    assert any(
        "methodology" in e.lower() or "provenance" in e.lower() or "abstention" in e.lower()
        for e in result["errors"]
    )


def test_provenance_section_satisfies_methodology() -> None:
    body = """
import Cite from "../../components/Cite.astro";

## Surface
Body. <Cite card="x" page={1} q="a" /> <Cite card="x" page={1} q="b" /> <Cite card="x" page={1} q="c" />

## Provenance of this entry
Closing methodology paragraph.
"""
    result = validate_finds_entry(_VALID_FRONTMATTER + body)
    assert result["ok"], result["errors"]


def test_why_in_archive_section_satisfies_methodology() -> None:
    """Existing entries use varied wording — 'Why X is in this archive',
    'What the file establishes', etc. All are valid methodology blocks."""
    body = """
import Cite from "../../components/Cite.astro";

## Surface
Body. <Cite card="x" page={1} q="a" /> <Cite card="x" page={1} q="b" /> <Cite card="x" page={1} q="c" />

## Why this card is in this archive
Closing paragraph.
"""
    result = validate_finds_entry(_VALID_FRONTMATTER + body)
    assert result["ok"], result["errors"]


def test_what_we_are_not_claiming_satisfies_methodology() -> None:
    """`What we're not claiming` is the explicit-limits flavor of the
    abstention block."""
    body = """
import Cite from "../../components/Cite.astro";

## Surface
Body. <Cite card="x" page={1} q="a" /> <Cite card="x" page={1} q="b" /> <Cite card="x" page={1} q="c" />

## What we're not claiming
We are not claiming X.
"""
    result = validate_finds_entry(_VALID_FRONTMATTER + body)
    assert result["ok"], result["errors"]


# --- Soft warnings (word count) ---


def test_too_short_body_warns_but_does_not_fail() -> None:
    """Operator flexibility: very short entries may be valid (e.g. a
    minimalist primary-source pin). Warn but don't fail."""
    result = validate_finds_entry(_valid_entry())
    # _VALID_BODY is short — well under the 800-word soft minimum
    assert result["ok"], result["errors"]
    assert any("word" in w.lower() for w in result["warnings"])


# --- Stats output ---


def test_stats_includes_word_count_and_citation_count() -> None:
    result = validate_finds_entry(_valid_entry())
    assert "word_count" in result["stats"]
    assert "citation_count" in result["stats"]
    assert "h2_section_count" in result["stats"]
    assert result["stats"]["word_count"] > 0


# --- Overlap gate: a shared card needs a link or a declared supplement ---


def _mini_entry(
    cards: list[str], link_to: str | None = None, supplements: str | None = None
) -> str:
    lines = ["---", 'title: "Sample"', "cards:"]
    lines += [f"  - {c}" for c in cards]
    if supplements is not None:
        lines.append(f"supplements: {supplements}")
    lines.append("---")
    body = f"\nSee [the other entry](/finds/{link_to}).\n" if link_to else "\n"
    return "\n".join(lines) + body


def test_shared_card_without_link_fails_overlap_gate() -> None:
    entries = {
        "entry-a": _mini_entry(["sharedcard123"]),
        "entry-b": _mini_entry(["sharedcard123"]),
    }
    errors = check_finds_overlap(entries)
    assert len(errors) == 1
    assert "entry-a" in errors[0]
    assert "entry-b" in errors[0]
    assert "sharedcard123" in errors[0]


def test_shared_card_with_one_way_link_passes() -> None:
    entries = {
        "entry-a": _mini_entry(["sharedcard123"], link_to="entry-b"),
        "entry-b": _mini_entry(["sharedcard123"]),
    }
    assert check_finds_overlap(entries) == []


def test_shared_card_with_reverse_link_passes() -> None:
    entries = {
        "entry-a": _mini_entry(["sharedcard123"]),
        "entry-b": _mini_entry(["sharedcard123"], link_to="entry-a"),
    }
    assert check_finds_overlap(entries) == []


def test_shared_card_with_supplements_declaration_passes() -> None:
    entries = {
        "entry-a": _mini_entry(["sharedcard123"], supplements="entry-b"),
        "entry-b": _mini_entry(["sharedcard123"]),
    }
    assert check_finds_overlap(entries) == []


def test_supplements_naming_nonexistent_slug_fails() -> None:
    entries = {
        "entry-a": _mini_entry(["sharedcard123"], supplements="does-not-exist"),
    }
    errors = check_finds_overlap(entries)
    assert any("does-not-exist" in e and "entry-a" in e for e in errors)


def test_no_overlap_when_no_shared_cards() -> None:
    entries = {
        "entry-a": _mini_entry(["cardone"]),
        "entry-b": _mini_entry(["cardtwo"]),
    }
    assert check_finds_overlap(entries) == []


def test_supplements_naming_itself_fails() -> None:
    entries = {
        "entry-a": _mini_entry(["sharedcard123"], supplements="entry-a"),
        "entry-b": _mini_entry(["sharedcard123"]),
    }
    errors = check_finds_overlap(entries)
    assert any("entry-a" in e and "itself" in e for e in errors)
    assert any("entry-b" in e and "no link" in e for e in errors)


def test_inline_cards_list_is_read_by_the_gate() -> None:
    inline = '---\ntitle: "Sample"\ncards: ["sharedcard123", \'other\']\n---\n\nbody\n'
    entries = {"entry-a": inline, "entry-b": _mini_entry(["sharedcard123"])}
    errors = check_finds_overlap(entries)
    assert len(errors) == 1
    assert "sharedcard123" in errors[0]


# --- Integration: every committed finds entry passes the gate ---


def test_every_committed_finds_entry_validates() -> None:
    """The validator must not fail on entries that are already merged
    and live on the public site. If this fails, the validator rule is
    too strict for current practice; relax it (or fix the entry)."""
    from pathlib import Path

    finds_dir = Path(__file__).resolve().parents[2] / "web" / "src" / "content" / "finds"
    if not finds_dir.is_dir():
        pytest.skip("finds dir not present")

    failed = committed_entry_failures(finds_dir)
    if failed:
        msgs = "\n".join(f"  {n}: {errs}" for n, errs in failed[:10])
        pytest.fail(f"{len(failed)} merged entry/entries fail validation:\n{msgs}")


def committed_entry_failures(finds_dir) -> list[tuple[str, list[str]]]:
    """The entries in ``finds_dir`` with a blocking validator error. A
    structural rule (citation count, methodology block, a defaulted field)
    only warns, as in release-gate 5b, so it does not fail the corpus."""
    from pursue_index.finds_validator import blocking_errors

    failed: list[tuple[str, list[str]]] = []
    for path in sorted(finds_dir.glob("*.mdx")):
        result = validate_finds_entry(path.read_text())
        blocking = blocking_errors(result["errors"])
        if blocking:
            failed.append((path.name, blocking))
    return failed


def test_every_committed_finds_entry_passes_overlap_gate() -> None:
    """Every shared-card pair in the committed corpus must be linked (in
    either direction) or have a `supplements:` declaration. If this
    fails, add the missing cross-link or `supplements:` field."""
    from pathlib import Path

    finds_dir = Path(__file__).resolve().parents[2] / "web" / "src" / "content" / "finds"
    if not finds_dir.is_dir():
        pytest.skip("finds dir not present")

    entries = {path.stem: path.read_text() for path in finds_dir.glob("*.mdx")}
    errors = check_finds_overlap(entries)
    if errors:
        pytest.fail("finds overlap gate failed:\n" + "\n".join(f"  {e}" for e in errors))


# --- Frontmatter is read as YAML (#195) ---


def _raw_entry(frontmatter: str, body: str = "\n") -> str:
    return f"---\n{frontmatter}\n---\n{body}"


def test_single_quoted_supplements_is_read() -> None:
    entries = {
        "entry-a": _raw_entry("title: A\ncards:\n  - sharedcard123\nsupplements: 'entry-b'"),
        "entry-b": _raw_entry("title: B\ncards:\n  - sharedcard123"),
    }
    assert check_finds_overlap(entries) == []


def test_supplements_with_a_trailing_comment_is_read() -> None:
    entries = {
        "entry-a": _raw_entry("title: A\ncards: [sharedcard123]\nsupplements: entry-b  # follow-up"),
        "entry-b": _raw_entry("title: B\ncards: [sharedcard123]"),
    }
    assert check_finds_overlap(entries) == []


def test_a_multi_line_flow_list_of_cards_is_read() -> None:
    entries = {
        "entry-a": _raw_entry('title: A\ncards: [\n  "othercard",\n  "sharedcard123",\n]'),
        "entry-b": _raw_entry("title: B\ncards:\n  - sharedcard123"),
    }
    errors = check_finds_overlap(entries)
    assert len(errors) == 1 and "sharedcard123" in errors[0]


def test_an_all_digit_card_id_keeps_its_leading_zeros() -> None:
    entries = {
        "entry-a": _raw_entry("title: A\ncards:\n  - 0123456789012345"),
        "entry-b": _raw_entry('title: B\ncards:\n  - "0123456789012345"'),
    }
    errors = check_finds_overlap(entries)
    assert len(errors) == 1 and "0123456789012345" in errors[0]


def test_invalid_frontmatter_yaml_is_reported() -> None:
    errors = check_finds_overlap({"entry-a": _raw_entry("title: [unclosed")})
    assert len(errors) == 1 and "'entry-a' frontmatter is not valid YAML" in errors[0]


def test_deeply_nested_yaml_is_reported_not_raised() -> None:
    fm = "title: A\ncards: " + "[" * 5000 + "]" * 5000
    errors = check_finds_overlap({"entry-a": _raw_entry(fm)})
    assert len(errors) == 1 and "not valid YAML" in errors[0]


def test_a_card_item_that_is_not_a_string_is_reported() -> None:
    errors = check_finds_overlap({"entry-a": _raw_entry("title: A\ncards:\n  - [nested]\n  - abc")})
    assert errors == ["'entry-a' cards: lists an item that is not a card id string"]


def test_yaml_aliases_are_refused() -> None:
    fm = "title: A\na: &x [sharedcard123, sharedcard123]\ncards: *x"
    errors = check_finds_overlap({"entry-a": _raw_entry(fm)})
    assert len(errors) == 1 and "aliases are not allowed" in errors[0]


# --- main() checks a given entry for overlap against the whole corpus (#195) ---


def test_main_with_a_path_checks_overlap_against_the_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import sys

    from pursue_index import finds_validator

    corpus = tmp_path / "web" / "src" / "content" / "finds"
    corpus.mkdir(parents=True)
    (corpus / "existing.mdx").write_text(_valid_entry())
    new = tmp_path / "new-entry.mdx"
    new.write_text(_valid_entry())  # cites the same cards, with no link
    monkeypatch.setattr(finds_validator, "_resolve_repo_root", lambda: tmp_path)
    monkeypatch.setattr(sys, "argv", ["finds_validator", str(new)])
    assert finds_validator.main() == 1
    out = capsys.readouterr().out
    assert "OVERLAP" in out and "existing" in out and "new-entry" in out
    assert "existing.mdx: PASS" not in out  # structural checks stay on the given path
