"""The published review claim matches ``data/vision-review-record.json``.

The record says which cards' image descriptions the Operator confirmed, when the
confirmation was given, and what it leaves out: reticle positions (where an
object sits against the crosshair or tick marks) are the vision model's own
readings. Every place that makes the review claim must state that exception, and
a card added to the observations index must be confirmed and recorded before
this passes.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
RECORD = REPO / "data" / "vision-review-record.json"
OBSERVATIONS = REPO / "web" / "src" / "data" / "image-observations"
PAGES = REPO / "web" / "src" / "pages"
FINDS = REPO / "web" / "src" / "content" / "finds"
ANCHOR = "vision-review-record"
CASE_FINDS = (
    "web/src/content/finds/helicopter-case-2025-imagery.mdx",
    "web/src/content/finds/fbi-usper-2025-orb.mdx",
    "web/src/content/finds/odni-uap-d001-usper-narrative.mdx",
)
CLAIM_SITES = (
    "data/vision-review-record.json",
    "src/pursue_index/cli/embed_cli.py",
    "web/public/llms-full.txt",
    "web/src/data/image-observations/index.json",
    "web/src/pages/about.astro",
    "web/src/pages/index.astro",
    "web/src/pages/methodology.astro",
    *CASE_FINDS,
)

_CLAIM = re.compile(
    r"operator[-\s]+(?:verified|reviewed|confirmed)"
    r"|(?<!not )(?:verified|reviewed|confirmed)\s+by\s+the\s+operator",
    re.IGNORECASE,
)
_EXCEPTION = re.compile(
    r"except (?:for )?reticle positions, which are the vision model's own readings",
    re.IGNORECASE,
)
# Prose that places something against the crosshair, reticle or tick marks.
_POSITION = re.compile(
    r"reticle position|crosshair center|tick[- ]units?\b|approximately \([+-]", re.IGNORECASE
)
_FIRST_HAND = re.compile(
    r"first[-\s]hand\s+examination|direct\s+(?:\w+\s+)?examination|examined\s+directly",
    re.IGNORECASE,
)
# A line break plus the comment or string punctuation that can split a phrase.
_WRAP = re.compile(r"\"?\s*\n\s*(?:#+|//|\*|\")?\s*")
# How far from a claim, in characters of flattened text, its exception may be.
_NEAR = 300
# Source documents, upstream manifests and derived payloads: not our claims.
_NOT_OUR_WORDS = ("data/altered-ocr", "data/external/", "data/manifests/", "web/public/data/")
# "operator verified" about something other than an image description.
_UNRELATED = {
    ".github/workflows/deploy-cf.yml",
    "docs/ocr-benchmark.md",
    "scripts/classify_no_text_layer_visually.py",
    "tests/unit/test_poll_freshness.py",
    "tests/unit/test_vision_review_record.py",
}


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _review() -> dict:
    (review,) = _load(RECORD)["reviews"]
    return review


def _excepted() -> list[str]:
    (exception,) = _review()["exceptions"]
    return exception["card_ids"]


def _flat(text: str) -> str:
    """``text`` without markup tags, every wrapped line joined."""
    return re.sub(r"\s+", " ", _WRAP.sub(" ", re.sub(r"</?[a-z][^>]*>", " ", text)))


def _bare_claims(text: str) -> list[str]:
    """Each review claim in ``text`` with no exception stated near it."""
    flat = _flat(text)
    return [
        flat[max(0, m.start() - 60) : m.end() + 60]
        for m in _CLAIM.finditer(flat)
        if not _EXCEPTION.search(flat[max(0, m.start() - _NEAR) : m.end() + _NEAR])
    ]


def _tracked_text() -> list[tuple[str, str]]:
    listed = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, check=True
    ).stdout.decode("utf-8")
    out = []
    for rel in filter(None, listed.split("\0")):
        path = REPO / rel
        if rel in _UNRELATED or rel.startswith(_NOT_OUR_WORDS) or not path.is_file():
            continue
        try:
            out.append((rel, path.read_text(encoding="utf-8")))
        except UnicodeDecodeError:
            continue
    return out


def _sidecars() -> dict[str, dict]:
    return {p.stem: _load(p) for p in OBSERVATIONS.glob("*.json") if p.stem != "index"}


def _gives_reticle_position(sidecar: dict) -> bool:
    return any(
        (page.get("tracked_object") or {}).get("position_reticle_units") is not None
        or _POSITION.search(json.dumps(page, ensure_ascii=False))
        for page in sidecar["pages"]
    )


def test_the_record_covers_every_indexed_card_once() -> None:
    indexed = _load(OBSERVATIONS / "index.json")["card_ids"]
    assert len(indexed) == 76
    assert sorted(_review()["card_ids"]) == sorted(indexed)
    assert sorted(_sidecars()) == sorted(indexed)


def test_the_record_dates_the_confirmation_not_the_review() -> None:
    review = _review()
    assert review["reviewer"] == "Operator"
    assert review["confirmed_on"] == "2026-12-08"
    for path in (RECORD, PAGES / "methodology.astro"):
        assert "reviewed_on" not in path.read_text(encoding="utf-8")


def test_every_card_with_a_reticle_position_is_in_the_exception() -> None:
    affected = {card_id for card_id, sidecar in _sidecars().items() if _gives_reticle_position(sidecar)}
    assert affected
    assert sorted(_excepted()) == sorted(affected)


def test_every_excepted_sidecar_states_the_exception() -> None:
    sidecars = _sidecars()
    silent = [c for c in _excepted() if not _EXCEPTION.search(sidecars[c].get("provenance_note", ""))]
    assert silent == []


@pytest.mark.parametrize(
    ("text", "bare"),
    [
        ("our own operator-\n    reviewed text", 1),
        ('"reviewed by the "\n    "Operator"', 1),
        ("reviewed by the Operator, except reticle\n positions, which are the vision model's own readings", 0),
        ("the vision model's own reading, not\n verified by the Operator", 0),
    ],
)
def test_the_scan_finds_a_claim_without_the_exception(text: str, bare: int) -> None:
    assert len(_bare_claims(text)) == bare


def test_no_tracked_file_makes_the_claim_without_the_exception() -> None:
    files = _tracked_text()
    assert {rel for rel, _ in files} >= set(CLAIM_SITES)
    assert [f"{rel}: {claim}" for rel, text in files for claim in _bare_claims(text)] == []


@pytest.mark.parametrize("rel", CLAIM_SITES)
def test_each_claim_site_states_the_exception(rel: str) -> None:
    flat = _flat((REPO / rel).read_text(encoding="utf-8"))
    assert _CLAIM.search(flat)
    assert _EXCEPTION.search(flat)


def test_every_page_that_makes_the_claim_links_the_record() -> None:
    claiming = [
        path
        for path in [*PAGES.rglob("*.astro"), *FINDS.glob("*.mdx")]
        if _CLAIM.search(_flat(path.read_text(encoding="utf-8")))
    ]
    assert {p.name for p in claiming} >= {"index.astro", "about.astro", "methodology.astro"}
    unlinked = [p.name for p in claiming if f"#{ANCHOR}" not in p.read_text(encoding="utf-8")]
    assert unlinked == []


def test_the_methodology_page_renders_the_record_and_the_reticle_method() -> None:
    source = (PAGES / "methodology.astro").read_text(encoding="utf-8")
    assert f'id="{ANCHOR}"' in source
    assert "data/vision-review-record.json" in source
    assert "review.confirmed_on" in source
    assert "exception.card_ids" in source
    assert "cannot be determined from the record" in _flat(source)


def test_no_finds_text_describes_a_first_hand_examination() -> None:
    published = [*FINDS.glob("*.mdx"), *(REPO / "web" / "public").glob("llms*.txt")]
    assert {p.name for p in published} >= {"llms-full.txt", "helicopter-case-2025-imagery.mdx"}
    found = [
        f"{path.name}: {flat[max(0, m.start() - 40) : m.end() + 40]}"
        for path in published
        for flat in [_flat(path.read_text(encoding="utf-8"))]
        for m in _FIRST_HAND.finditer(flat)
    ]
    assert found == []
