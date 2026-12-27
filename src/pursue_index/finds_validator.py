"""Structural validator for `/finds` `.mdx` entries.

Bottom-of-the-stack baseline gate that any entry — hand-written or
bot-opened from the autonomous-finds-pipeline — must pass before
editorial review. The validator does NOT enforce voice, style, or
novelty; those are upstream concerns (writer-agent contract + pipeline
pre-filter). What it DOES enforce is the structural minimum:

1. Frontmatter is present and complete (title, summary, tags, cards,
   published — the fields every entry needs to render correctly and to
   be cited by ID).
2. Citation density meets the editorial bar (≥3 `<Cite ...>` calls —
   the "verbatim citation" rule from the autonomous-finds-pipeline
   plan).
3. The entry contains an abstention / methodology / limits / provenance
   block (the closing editorial frame that prevents "just a wall of
   citations with no editorial framing"). Detected by section-heading
   pattern match against the wording used in the corpus today
   (Provenance, "Why X is in this archive", "What X does not say",
   "What we're not claiming", etc.).

The result is a dict with three top-level keys:

  ok        : bool                  — pass/fail
  errors    : list[str]             — what failed (drives the gate decision)
  warnings  : list[str]             — soft signals (don't gate; surface to operator)
  stats     : dict[str, int]        — word_count, citation_count, h2_section_count

Used in two places:

  * The CI `release-gate.yml` workflow runs this on every PR touching
    `web/src/content/finds/**`.
  * The autonomous-finds-pipeline (private) imports it via
    `from pursue_index.finds_validator import validate_finds_entry` and
    runs it before opening a PR. A draft that fails locally is never
    pushed.

Hand-rolled parser — no PyYAML dep so this can run in lean CI matrices
with just `pip install pytest`. The frontmatter format is YAML-shaped
but constrained enough that a regex-based extractor suffices.

The cross-entry "shared card needs a link or a declared supplement"
gate lives in the sibling module `finds_overlap` (re-exported here as
`check_finds_overlap`) to keep this module under the architecture
line-count cap; frontmatter/body splitting shared by both lives in
`finds_frontmatter`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pursue_index.finds_frontmatter import body_text as _body_text
from pursue_index.finds_frontmatter import extract_frontmatter as _extract_frontmatter
from pursue_index.finds_overlap import check_finds_overlap
from pursue_index.finds_v2_rules import PublishedText, load_published_text, v2_warnings
from pursue_index.paths import repo_root as _resolve_repo_root

__all__ = ["check_finds_overlap", "validate_finds_entry"]

# Required frontmatter fields. Per the plan's "frontmatter complete" rule
# and the conventions established by the 21 entries committed as of
# 2026-05-15. `updated` is treated as optional because not every entry
# has been updated post-publish.
_REQUIRED_FRONTMATTER_FIELDS = (
    "title",
    "summary",
    "tags",
    "cards",
    "published",
)

# The fields web/src/content.config.ts requires (no default): without one the
# build fails, so a missing one stays blocking. The rest only warn.
_SCHEMA_REQUIRED_FIELDS = ("title", "summary", "published")

# Minimum verbatim-citation count per the autonomous-finds-pipeline plan.
_MIN_CITATIONS = 3

# Soft word-count band for warnings. Existing entries span 1600-2900
# words; we set the warning floor generously low (800) to allow
# minimalist primary-source pins (e.g. a single-document teletype
# annotation) and the warning ceiling generously high (5000) to allow
# multi-document reader's-guides. Outside this band → warning, not
# error. Operator can override per-entry.
_WORD_COUNT_SOFT_MIN = 800
_WORD_COUNT_SOFT_MAX = 5000

# Methodology / abstention section heading patterns. The existing
# corpus uses varied wording for the closing editorial frame:
#   - "Provenance of this entry"  (6 entries)
#   - "Why X is in (this | the) archive | corpus"  (~6 entries)
#   - "Why it's in the corpus"  (muroc-1947)
#   - "What the file establishes" / "doesn't establish"
#   - "What the file is, and what it isn't"  (62-hq readers guide)
#   - "What we're not claiming"
#   - "What the document does not say"
#   - "What this means for citing the corpus"
#   - "What to read instead"
# Two layers:
#   1. Explicit framing keywords (provenance, methodology, limits, etc.)
#      anywhere in the heading
#   2. Headings starting with "Why" or "What" that include a corpus/
#      archive/limits-shape word later in the heading
# The pattern accepts all of these without false-positiving on a
# generic "## What the document is" surface description (which has
# none of the methodology keywords in any of the right positions).
_METHODOLOGY_HEADING_PATTERN = re.compile(
    r"^##\s+(?:"
    # Layer 1 — explicit framing keywords
    r".*?\b(?:provenance|methodology|caveats?|disclaim\w*|preserv\w+)\b"
    r"|"
    # Layer 2 — "Why X (in | in the) (archive|corpus|file|case|record)"
    r"why\b.*?\b(?:archive|corpus|file|case|record|entry|surface)s?\b"
    r"|"
    # Layer 3 — "What ... (not | doesn't | isn't | don't | aren't | n't)"
    # — the explicit-limits abstention shape
    r"what\b.*?\b(?:not|don't|doesn't|isn't|aren't|n't|never)\b"
    r"|"
    # Layer 4 — "What ... (establish | establishes)" — what the
    # document does or doesn't establish
    r"what\b.*?\b(?:establish\w*|prove\w*|claim\w*)\b"
    r"|"
    # Layer 5 — "What ... (means | mean for) ..." — methodology framing
    r"what\b.*?\b(?:means?|implicat\w+)\b"
    r"|"
    # Layer 6 — "What to read" (e.g. "What to read instead" — pointers
    # to additional context, an abstention by redirection)
    r"what\s+to\s+read"
    r")",
    re.IGNORECASE | re.MULTILINE,
)

_CITE_TAG = re.compile(r"<Cite\s+card=", re.IGNORECASE)
_FRONTMATTER_FIELD = re.compile(r"^([a-zA-Z_][a-zA-Z0-9_]*)\s*:", re.MULTILINE)
_H2_HEADING = re.compile(r"^##\s+\S", re.MULTILINE)


def _frontmatter_fields(fm_text: str) -> set[str]:
    """Top-level field names present in the frontmatter block.

    A 'top-level' field is a key at column 0 (not indented under a
    parent), regardless of value shape (scalar, list, etc.).
    """
    found: set[str] = set()
    for line in fm_text.splitlines():
        # Skip continuation lines (any leading whitespace)
        if line and not line[0].isspace():
            m = _FRONTMATTER_FIELD.match(line)
            if m:
                found.add(m.group(1))
    return found


def _word_count(body: str) -> int:
    """Naive whitespace-token count over the body. Includes the import
    line and section headings — close enough for the soft band check."""
    return len(body.split())


def _citation_count(body: str) -> int:
    return len(_CITE_TAG.findall(body))


def _h2_section_count(body: str) -> int:
    return len(_H2_HEADING.findall(body))


def _has_methodology_block(body: str) -> bool:
    return bool(_METHODOLOGY_HEADING_PATTERN.search(body))


MISSING_FRONTMATTER_MESSAGE = "missing frontmatter block (expected `---` delimiters at top)"


def blocking_errors(errors: list[str]) -> list[str]:
    """The errors that mean the entry would not build: no frontmatter block, or
    a field the site schema requires is missing. The rest are density findings."""
    return [
        e
        for e in errors
        if e == MISSING_FRONTMATTER_MESSAGE
        or any(e == _missing_field_message(f) for f in _SCHEMA_REQUIRED_FIELDS)
    ]


def structural_errors(errors: list[str]) -> list[str]:
    """The density findings: fewer cites than the minimum, no methodology block,
    a frontmatter field the schema defaults. They warn unless ``--strict``."""
    blocking = set(blocking_errors(errors))
    return [e for e in errors if e not in blocking]


def _missing_field_message(field: str) -> str:
    return f"frontmatter: required field `{field}` is missing"


def validate_finds_entry(text: str, *, published: PublishedText | None = None) -> dict[str, Any]:
    """Validate a single `.mdx` finds entry against the structural AC.

    Returns a dict with ``ok``, ``errors``, ``warnings``, ``stats``.
    See module docstring for field semantics. ``published`` carries the
    page text and card types the quote, page and transcript checks read;
    without it only the text-pattern check runs. Those checks only ever
    add to ``warnings``.
    """
    errors: list[str] = []
    warnings: list[str] = []

    fm_text = _extract_frontmatter(text)
    if fm_text is None:
        errors.append(MISSING_FRONTMATTER_MESSAGE)
        body = text
    else:
        present = _frontmatter_fields(fm_text)
        missing = [f for f in _REQUIRED_FRONTMATTER_FIELDS if f not in present]
        for field in missing:
            errors.append(_missing_field_message(field))
        body = _body_text(text)

    cite_count = _citation_count(body)
    if cite_count < _MIN_CITATIONS:
        errors.append(
            f"too few verbatim citations: found {cite_count} `<Cite>` tag(s), "
            f"need at least {_MIN_CITATIONS}"
        )

    if not _has_methodology_block(body):
        errors.append(
            "missing methodology / abstention / provenance section. "
            "Add a `## Provenance of this entry`, `## Why this card is in this archive`, "
            "`## What we're not claiming`, or similar closing editorial frame."
        )

    words = _word_count(body)
    if words < _WORD_COUNT_SOFT_MIN:
        warnings.append(
            f"word count {words} is below the soft minimum {_WORD_COUNT_SOFT_MIN}; "
            "entry may be too sparse for an editorial frame"
        )
    elif words > _WORD_COUNT_SOFT_MAX:
        warnings.append(
            f"word count {words} is above the soft maximum {_WORD_COUNT_SOFT_MAX}; "
            "consider splitting into multiple entries"
        )

    warnings.extend(v2_warnings(text, published))

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "word_count": words,
            "citation_count": cite_count,
            "h2_section_count": _h2_section_count(body),
        },
    }


def _format_report(path: Path, result: dict[str, Any], strict: bool = True) -> str:
    """One entry's report. Unless ``strict``, structural findings print as WARN."""
    failed = bool(result["errors"] if strict else blocking_errors(result["errors"]))
    lines = [f"{path}: {'FAIL' if failed else 'PASS'}"]
    s = result["stats"]
    lines.append(
        f"  stats: word_count={s['word_count']} "
        f"citation_count={s['citation_count']} "
        f"h2_section_count={s['h2_section_count']}"
    )
    demoted = [] if strict else structural_errors(result["errors"])
    for e in result["errors"]:
        if e not in demoted:
            lines.append(f"  ERROR: {e}")
    for w in [*demoted, *result["warnings"]]:
        lines.append(f"  WARN: {w}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entry: `python -m pursue_index.finds_validator <path...>`, or
    `pursue ops finds-validate <path...>` (which passes ``argv``).

    Exits 0 unless an entry would break the build (no frontmatter block, or a
    field the site schema requires is missing) or the overlap check fails;
    density findings (citation count, methodology block, defaulted fields)
    print as WARN. ``--strict`` makes those exit 1 as well. With no args,
    validates every `.mdx` in `web/src/content/finds/`. Structural checks run
    on the given paths only; the overlap check runs on the given paths plus
    the whole corpus.
    """
    import sys

    corpus = sorted((_resolve_repo_root() / "web" / "src" / "content" / "finds").glob("*.mdx"))
    args = sys.argv[1:] if argv is None else list(argv)
    strict = "--strict" in args
    given = [a for a in args if a != "--strict"]
    paths = [Path(a) for a in given] if given else corpus

    # The overlap check always sees the whole corpus, so a new entry passed
    # alone is still checked against every existing one; a given path
    # replaces the corpus copy of the same slug.
    entries: dict[str, str] = {p.stem: p.read_text() for p in corpus}
    # Published page text is read once for the whole run.
    published = load_published_text(_resolve_repo_root())
    if published is None:
        print(
            "NOTE: published page text not found; quote, page and transcript checks skipped",
            file=sys.stderr,
        )
    any_failed = False
    for p in paths:
        text = p.read_text()
        entries[p.stem] = text
        result = validate_finds_entry(text, published=published)
        print(_format_report(p, result, strict))
        if result["errors"] if strict else blocking_errors(result["errors"]):
            any_failed = True

    for overlap_error in check_finds_overlap(entries):
        print(f"OVERLAP: {overlap_error}")
        any_failed = True

    return 1 if any_failed else 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
