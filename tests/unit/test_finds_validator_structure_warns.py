"""GR3.6 (D-100-E7 row 21, 5b): the structural finds rules warn; broken ones block.

Citation density, the methodology block and the optional-with-default
frontmatter fields only describe how dense an entry is: the CLI prints them as
WARN and exits 0. A missing frontmatter block, or a field the site schema
requires (title, summary, published), breaks the build, so it still exits 1.
``--strict`` keeps the old behaviour for a caller that wants it. A citation to
a missing card is release-gate 5 (test_finds_citations.py), a separate row that
stays ``block``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from pursue_index import finds_validator
from pursue_index.finds_validator import (
    blocking_errors,
    structural_errors,
    validate_finds_entry,
)
from pursue_index.gates.registry import load_registry

ROOT = Path(__file__).resolve().parents[2]

_FM = """---
title: "Sample Entry"
summary: "A summary sentence longer than ten characters that explains the entry."
tags: ["fbi"]
cards:
  - bcf2e688dfbc220d
published: 2026-05-12
---
"""

_TWO_CITES = """
import Cite from "../../components/Cite.astro";

## What the document is

<Cite card="bcf2e688dfbc220d" page={70} q="x" />

<Cite card="b246c782b16be168" page={68} q="y" />

## Why this card is in this archive

Closing paragraph.
"""


def _run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str, *flags: str
) -> int:
    root = tmp_path / "repo"
    (root / "web" / "src" / "content" / "finds").mkdir(parents=True)
    entry = tmp_path / "entry.mdx"
    entry.write_text(text)
    monkeypatch.setattr(finds_validator, "_resolve_repo_root", lambda: root)
    monkeypatch.setattr(sys, "argv", ["finds_validator", *flags, str(entry)])
    return finds_validator.main()


def test_two_cites_warns_and_exits_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path, monkeypatch, _FM + _TWO_CITES) == 0
    out = capsys.readouterr().out
    assert "WARN: too few verbatim citations" in out
    assert "ERROR" not in out


def test_missing_methodology_block_warns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    body = _TWO_CITES.replace("## Why this card is in this archive", "## Closing")
    assert _run(tmp_path, monkeypatch, _FM + body) == 0
    assert "WARN: missing methodology" in capsys.readouterr().out


def test_strict_keeps_the_old_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path, monkeypatch, _FM + _TWO_CITES, "--strict") == 1
    assert "ERROR: too few verbatim citations" in capsys.readouterr().out


@pytest.mark.parametrize("dropped", ["title", "summary", "published"])
def test_a_field_the_schema_requires_still_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    dropped: str,
) -> None:
    fm = "\n".join(
        ln for ln in _FM.splitlines() if not ln.startswith(f"{dropped}:")
    ) + "\n"
    assert _run(tmp_path, monkeypatch, fm + _TWO_CITES) == 1
    assert f"ERROR: frontmatter: required field `{dropped}`" in capsys.readouterr().out


def test_missing_frontmatter_block_still_blocks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _run(tmp_path, monkeypatch, "no frontmatter\n" + _TWO_CITES) == 1


def test_a_defaulted_field_missing_only_warns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fm = "\n".join(ln for ln in _FM.splitlines() if not ln.startswith("tags:")) + "\n"
    assert _run(tmp_path, monkeypatch, fm + _TWO_CITES) == 0
    assert "WARN: frontmatter: required field `tags`" in capsys.readouterr().out


def test_result_splits_blocking_from_structural() -> None:
    result = validate_finds_entry(_FM + _TWO_CITES)
    assert blocking_errors(result["errors"]) == []
    assert structural_errors(result["errors"]) == result["errors"]
    assert len(result["errors"]) == 1  # the strict view is unchanged


def test_registry_rows_for_5_and_5b() -> None:
    rows = {r.id: r for r in load_registry(ROOT / "gates" / "checks.yaml").rows}
    assert rows["finds-citations"].cls == "block"
    assert rows["finds-citations"].harm == "broken"
    assert rows["finds-validator-structure"].cls == "warn"
    assert rows["finds-validator"].cls == "block"
    assert rows["finds-validator"].cmd == rows["finds-validator-structure"].cmd


def test_the_corpus_check_fails_only_on_blocking_errors(tmp_path: Path) -> None:
    """The main pytest job's corpus check must not stop an entry that 5b only
    warns about (here: two <Cite> tags, under the minimum)."""
    sys.path.insert(0, str(ROOT / "tests" / "unit"))
    try:
        from test_finds_validator import committed_entry_failures
    finally:
        sys.path.pop(0)
    finds = tmp_path / "finds"
    finds.mkdir()
    (finds / "two-cites.mdx").write_text(_FM + _TWO_CITES)
    assert committed_entry_failures(finds) == []

    (finds / "no-frontmatter.mdx").write_text(_TWO_CITES)
    names = [name for name, _ in committed_entry_failures(finds)]
    assert names == ["no-frontmatter.mdx"]

