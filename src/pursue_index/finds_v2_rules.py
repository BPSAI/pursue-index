"""Soft drafting-standard checks for `/finds` entries (warnings only).

Four checks, each reported as a warning that starts `v2 <rule>`:

  2.2  a double-quoted passage of four or more words outside a `<Cite>`
       occurs in the text of a card the entry cites (whitespace-collapsed
       match). A quotation of an already-published find opts out by sitting
       inside an element carrying the `data-published-find` attribute.
  2.3  no `<Cite>` points at a page whose text begins `[[IMAGE-OBSERVATIONS`.
  3.1  an entry that cites an audio or video card has a sentence stating
       the transcript's status.
  4.3  no US phone numbers, street addresses, or `AAP Person <n>` followed
       by a capitalized personal name.

These never produce errors. The `<Cite q>` match is the build's job and is
not repeated here. The page text and card types come from a
`PublishedText` that the caller reads once per run; checks 2.2, 2.3 and 3.1
need it and are skipped without it, check 4.3 is text-only.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pursue_index.finds_frontmatter import extract_frontmatter
from pursue_index.finds_handling_patterns import handling_warnings
from pursue_index.release.chunked_asset import read_asset_json

__all__ = ["PublishedText", "load_published_text", "v2_warnings"]

_MIN_QUOTE_WORDS = 4
_IMAGE_PAGE_PREFIX = "[[IMAGE-OBSERVATIONS"
_TRANSCRIPT_CARD_TYPES = frozenset({"AUD", "VID"})
_OPT_OUT_ATTRIBUTE = "data-published-find"


@dataclass(frozen=True)
class PublishedText:
    """Published page text {card_id: {page: text}} and {card_id: asset type}."""

    pages: Mapping[str, Mapping[int, str]] = field(default_factory=dict)
    card_types: Mapping[str, str] = field(default_factory=dict)


def load_published_text(root: Path) -> PublishedText | None:
    """Read the site's page text and the manifest's card types.

    Returns None when the page text is absent or unreadable, so the checks
    that need it are skipped rather than reported on guesses.
    """
    try:
        rows = read_asset_json(root / "web" / "public" / "data" / "pages.json")
        pages: dict[str, dict[int, str]] = {}
        for row in rows:
            if not isinstance(row["text"], str):
                continue
            pages.setdefault(row["card_id"], {}).setdefault(int(row["page"]), row["text"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    card_types: dict[str, str] = {}
    try:
        manifest = json.loads((root / "data" / "manifests" / "latest.json").read_text())
        card_types = {c["card_id"]: c["asset_type"] for c in manifest["cards"]}
    except (OSError, ValueError, KeyError, TypeError):
        card_types = {}
    return PublishedText(pages=pages, card_types=card_types)


# --- reading the entry ------------------------------------------------------

_CITE_TAG = re.compile(r"""<Cite\s((?:[^>"'{]|"[^"]*"|'[^']*'|\{[^}]*\})*?)/?>""", re.DOTALL)
_ANY_TAG = re.compile(
    r"""</?[A-Za-z][A-Za-z0-9.]*(?:\s(?:[^>"'{]|"[^"]*"|'[^']*'|\{[^}]*\})*)?/?>""", re.DOTALL
)
_OPT_OUT_SPAN = re.compile(
    rf"<(\w+)\b[^>]*\b{_OPT_OUT_ATTRIBUTE}\b[^>]*>.*?</\1\s*>", re.DOTALL
)
_CODE_FENCE = re.compile(r"^```.*?^```", re.DOTALL | re.MULTILINE)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_IMPORT_LINE = re.compile(r"^import\s.*$", re.MULTILINE)
_BLOCKQUOTE_MARK = re.compile(r"^([ \t]*)>", re.MULTILINE)
_PROSE_FIELD = re.compile(r"""^(?:title|subtitle|summary):\s*(["'])(.*)\1\s*$""")
_PARAGRAPH = re.compile(r"(?:[^\n]|\n(?!\s*\n))+")
_STRAIGHT_QUOTE = re.compile(r'"([^"]+)"')
_CURLY_QUOTE = re.compile(r"“([^”]+)”")
_ELLIPSIS = re.compile(r"\.{3,}|\. \. \.|…")


def _blank(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def _attr(attrs: str, name: str) -> str | None:
    hit = re.search(rf"\b{name}=(?:\{{(\d+)\}}|\"([^\"]*)\"|'([^']*)')", attrs)
    return next((g for g in hit.groups() if g is not None), None) if hit else None


def _prose_mask(text: str) -> str:
    """The entry with everything that is not prose replaced by spaces.

    Length and line breaks are kept, so offsets and line numbers still
    point into the original. Frontmatter keeps only the title, subtitle and
    summary values; tags (so `<Cite>` and its `q`), imports, code and the
    opt-out elements are blanked.
    """
    fm = extract_frontmatter(text)
    body_start = 0
    head = ""
    if fm is not None:
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
        assert match is not None
        body_start = match.end()
        kept: list[str] = []
        for line in text[:body_start].splitlines(keepends=True):
            body = line.rstrip("\r\n")
            field_match = _PROSE_FIELD.match(body)
            if field_match:
                start = field_match.start(2)
                inner = field_match.group(2).replace('\\"', ' "')
                kept.append(" " * start + inner + " " * (len(line) - start - len(inner)))
            else:
                kept.append(re.sub(r"[^\n]", " ", line))
        head = "".join(kept)
    body = text[body_start:]
    for pattern in (_CODE_FENCE, _IMPORT_LINE, _OPT_OUT_SPAN, _ANY_TAG, _INLINE_CODE):
        body = pattern.sub(_blank, body)
    body = _BLOCKQUOTE_MARK.sub(_blank, body)
    return head + body


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _cited_cards(text: str) -> set[str]:
    cards = {c for tag in _CITE_TAG.finditer(text) if (c := _attr(tag.group(1), "card"))}
    fm = extract_frontmatter(text)
    if fm is not None:
        in_cards = False
        for line in fm.splitlines():
            if re.match(r"^cards:\s*$", line):
                in_cards = True
            elif in_cards and re.match(r"^\s*-\s*[a-f0-9]{16}\s*$", line):
                cards.add(line.split("-", 1)[1].strip())
            elif line and not line[0].isspace():
                in_cards = False
    return cards


# --- 2.2 prose quotes -------------------------------------------------------


def _passages(quote: str) -> list[str]:
    """The checkable passages of one quoted string: split at ellipses, each
    trimmed of the punctuation that sits against the quote marks."""
    parts = (p.strip(" \t\n.,;:!?") for p in _ELLIPSIS.split(html.unescape(quote)))
    return [_collapse(p) for p in parts if p]


def _prose_quote_warnings(text: str, published: PublishedText) -> list[str]:
    cited = [c for c in _cited_cards(text) if c in published.pages]
    if not cited:
        return []
    corpus = [_collapse(page) for c in cited for page in published.pages[c].values()]
    warnings: list[str] = []
    for para in _PARAGRAPH.finditer(_prose_mask(text)):
        for pattern in (_STRAIGHT_QUOTE, _CURLY_QUOTE):
            for quote in pattern.finditer(para.group(0)):
                words = [w for w in quote.group(1).split() if re.search(r"\w", w)]
                if len(words) < _MIN_QUOTE_WORDS:
                    continue
                for passage in _passages(quote.group(1)):
                    if not any(passage in page for page in corpus):
                        line = _line_of(text, para.start() + quote.start())
                        shown = passage if len(passage) <= 80 else passage[:77] + "..."
                        warnings.append(
                            f'v2 2.2: line {line}: quoted passage "{shown}" is not in the '
                            "text of any card this entry cites (mark a quotation of a "
                            f"published find with {_OPT_OUT_ATTRIBUTE})"
                        )
    return warnings


# --- 2.3 vision-pass pages --------------------------------------------------


def _image_page_warnings(text: str, published: PublishedText) -> list[str]:
    warnings: list[str] = []
    seen: set[tuple[str, str]] = set()
    for tag in _CITE_TAG.finditer(text):
        card, page = _attr(tag.group(1), "card"), _attr(tag.group(1), "page")
        if not card or not page or not page.isdigit() or (card, page) in seen:
            continue
        seen.add((card, page))
        body = published.pages.get(card, {}).get(int(page))
        if body is not None and body.lstrip().startswith(_IMAGE_PAGE_PREFIX):
            warnings.append(
                f"v2 2.3: line {_line_of(text, tag.start())}: card {card} page {page} is "
                "image-description text, not document text; cite a document page"
            )
    return warnings


# --- 3.1 transcript status --------------------------------------------------

_TRANSCRIPT_SUBJECT = re.compile(
    r"\b(?:transcri\w*|speech-to-text|audio card|video card|ASR)\b", re.IGNORECASE
)
_TRANSCRIPT_STATUS = re.compile(
    r"\b(?:single[- ](?:engine|pass|source|transcri\w*)"
    r"|(?:not|never)\s+(?:yet\s+)?(?:been\s+)?(?:cross-?checked|checked|verified|corroborated)"
    r"|cross-?checked|un(?:checked|verified|corroborated)"
    r"|(?:second|independent)\s+(?:transcri\w+|reading|check)"
    r"|(?:checked|verified|compared)\s+against)\b",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _has_status_sentence(text: str) -> bool:
    for para in _PARAGRAPH.finditer(_prose_mask(text)):
        for sentence in _SENTENCE_END.split(_collapse(para.group(0))):
            if _TRANSCRIPT_SUBJECT.search(sentence) and _TRANSCRIPT_STATUS.search(sentence):
                return True
    return False


def _transcript_status_warnings(text: str, published: PublishedText) -> list[str]:
    media = sorted(
        c for c in _cited_cards(text) if published.card_types.get(c) in _TRANSCRIPT_CARD_TYPES
    )
    if not media or _has_status_sentence(text):
        return []
    return [
        f"v2 3.1: cites audio/video card(s) {', '.join(media)} but has no sentence stating "
        "the transcript's status (single-engine and not yet cross-checked, or "
        "cross-checked and against what)"
    ]


def v2_warnings(text: str, published: PublishedText | None = None) -> list[str]:
    """Every warning the checks above raise for one entry's text."""
    warnings: list[str] = []
    checks: list[Callable[[], list[str]]] = []
    if published is not None:
        pub = published
        checks += [
            lambda: _prose_quote_warnings(text, pub),
            lambda: _image_page_warnings(text, pub),
            lambda: _transcript_status_warnings(text, pub),
        ]
    checks.append(lambda: handling_warnings(text))
    for check in checks:
        # A check that raises is skipped with one warning; it never changes
        # the result's ok, errors or the exit code.
        try:
            warnings += check()
        except Exception as exc:
            warnings.append(f"v2: check skipped ({type(exc).__name__})")
    return warnings
