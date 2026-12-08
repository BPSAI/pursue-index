"""The published review claim matches ``data/vision-review-record.json``.

The record says which cards' image descriptions the Operator confirmed, when the
confirmation was given, and its exception: the Operator reviewed all the images
but could not confirm the reticle positions (where an object sits against the
crosshair or tick marks), which are the vision model's own readings. Every place
that makes the review claim must state that exception, no place may deny the
review, and a card added to the observations index must be confirmed and
recorded before this passes.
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
    r"except that the reticle positions could not be confirmed and are the vision model's own readings"
    r"|could not confirm the reticle positions[.,].{0,180}?the vision model's own reading",
    re.IGNORECASE,
)
# Wording that reads as if the Operator never looked at the positions.
_NOT_LOOKED_AT = re.compile(
    r"except (?:for )?reticle positions|(?:not|un)[- ]?(?:verified|reviewed) by the operator"
    r"|not covered, (?:reticle|\{exception)",
    re.IGNORECASE,
)
_DENIAL = re.compile(
    r"\b(?:not|never|n't)\b(?:\s+[\w-]+){0,4}?\s+(?:verified|reviewed)\b|\b(?:unverified|unreviewed)\b",
    re.IGNORECASE,
)
# What a denial may not be about. "Those descriptions" points back at one.
_IMAGE_TEXT = re.compile(
    r"\b(?:image|vision|photo|picture)[- ](?:\w+ )?(?:description|observation)s?\b"
    r"|\bimage-only (?:page|card)s?\b|\b(?:the|that|these|those) (?:image )?descriptions?\b",
    re.IGNORECASE,
)
_RETICLE = re.compile(r"\breticle (?:position|reading)s?\b", re.IGNORECASE)
_VIDEO = re.compile(r"\bvideos?\b", re.IGNORECASE)
# Quotes, operators and template braces between the pieces of a built sentence.
_CODE_JOINTS = re.compile(r"[`\"'+{}$]")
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


def _denials(text: str) -> list[str]:
    """Each clause that says image text was not reviewed or verified.

    A clause ends at a full stop or semicolon. Naming a transcript in the same
    clause does not excuse it: "image descriptions and audio transcripts are not
    verified" still denies the first. A denial whose nearest subject is the
    reticle positions is the exception itself.
    """
    flat = re.sub(r"\s+", " ", _CODE_JOINTS.sub(" ", _flat(text)))
    out = []
    for clause in re.split(r"[.;](?=\s|$)", flat):
        for m in _DENIAL.finditer(clause):
            subjects = list(_IMAGE_TEXT.finditer(clause))
            if not subjects or (_VIDEO.search(clause) and not re.search(r"\bimage", clause, re.I)):
                continue
            reticle = [r.end() for r in _RETICLE.finditer(clause[: m.start()])]
            if reticle and reticle[-1] > max((s.end() for s in subjects if s.end() <= m.start()), default=0):
                continue
            out.append(clause[max(0, m.start() - 120) : m.end() + 40].strip())
    return out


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


def _image_sidecars(directory: Path = OBSERVATIONS) -> dict[str, dict]:
    """Every sidecar the record has to cover. It covers no video."""
    sidecars = {p.stem: _load(p) for p in directory.glob("*.json") if p.stem != "index"}
    return {card_id: s for card_id, s in sidecars.items() if s.get("kind") != "video-keyframes"}


def _counted_images(cards: list[dict]) -> set[str]:
    """Cards whose description the coverage text calls reviewed: never a video's."""
    return {
        c["card_id"]
        for c in cards
        if c.get("vision_text_pages")
        or (c["status"] in _DESCRIBED and c["asset_types"] != ["VID"])
    }


# Version 1 of the payload gave every described card ``unverified_vision``;
# version 2 gives a recorded one ``operator_reviewed_vision``.
_DESCRIBED = ("operator_reviewed_vision", "unverified_vision")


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
    assert sorted(_image_sidecars()) == sorted(indexed)


def test_the_record_dates_the_confirmation_not_the_review() -> None:
    review = _review()
    assert review["reviewer"] == "Operator"
    assert review["confirmed_on"] == "2026-12-08"
    for path in (RECORD, PAGES / "methodology.astro"):
        assert "reviewed_on" not in path.read_text(encoding="utf-8")


def test_every_card_with_a_reticle_position_is_in_the_exception() -> None:
    affected = {card_id for card_id, sidecar in _image_sidecars().items() if _gives_reticle_position(sidecar)}
    assert affected
    assert sorted(_excepted()) == sorted(affected)


def test_every_excepted_sidecar_states_the_exception() -> None:
    sidecars = _image_sidecars()
    silent = [c for c in _excepted() if not _EXCEPTION.search(sidecars[c].get("provenance_note", ""))]
    assert silent == []


@pytest.mark.parametrize(
    ("text", "bare"),
    [
        ("our own operator-\n    reviewed text", 1),
        ('"reviewed by the "\n    "Operator"', 1),
        (
            "reviewed by the Operator, except that the reticle\n positions could not be "
            "confirmed and are the vision model's own readings",
            0,
        ),
        ("reviewed by the Operator, except reticle positions", 1),
        ("the vision model's own reading, not\n confirmed by the Operator", 0),
    ],
)
def test_the_scan_finds_a_claim_without_the_exception(text: str, bare: int) -> None:
    assert len(_bare_claims(text)) == bare


def test_no_tracked_file_makes_the_claim_without_the_exception() -> None:
    files = _tracked_text()
    assert {rel for rel, _ in files} >= set(CLAIM_SITES)
    assert [f"{rel}: {claim}" for rel, text in files for claim in _bare_claims(text)] == []


@pytest.mark.parametrize(
    ("text", "denied"),
    [
        ("30 image descriptions are not yet independently verified.", 1),
        ("1 image description and 2 audio transcripts are not yet independently verified.", 1),
        ("Image-only pages have not been reviewed.", 1),
        ("The image observations are unverified", 1),
        ("unreviewed vision\n    descriptions", 1),
        ('OCR; ${n === 1 ? "that description is" : "those descriptions are"} ` +\n  `not yet verified.`', 1),
        ("16 audio transcripts are not yet independently verified.", 0),
        ("Image descriptions were reviewed by the Operator; the transcripts are not yet verified.", 0),
        ("Image descriptions were reviewed, but reticle positions are not verified", 0),
        ("The vision descriptions of videos are not yet reviewed.", 0),
        ("2 video descriptions are machine-written, not yet reviewed.", 0),
        ("Video observations: machine-written, not yet reviewed", 0),
        ("1 image description and 2 video descriptions are machine-written, not yet reviewed.", 1),
        ("1 not yet reviewed", 0),
    ],
)
def test_the_scan_finds_a_denial_of_the_review(text: str, denied: int) -> None:
    assert len(_denials(text)) == denied


def test_no_tracked_file_denies_the_review() -> None:
    assert [f"{rel}: {d}" for rel, text in _tracked_text() for d in _denials(text)] == []


def test_no_wording_says_the_positions_were_left_out_of_the_review() -> None:
    """The Operator looked at every image; the positions could not be confirmed."""
    review = _review()
    (exception,) = review["exceptions"]
    assert "reviewed all the images" in review["statement"]
    assert "reviewed these images but could not confirm the reticle positions" in exception["statement"]
    found = [
        f"{rel}: {flat[max(0, m.start() - 60) : m.end() + 60]}"
        for rel, text in _tracked_text()
        for flat in [_flat(text)]
        for m in _NOT_LOOKED_AT.finditer(flat)
    ]
    assert found == []


def test_every_vision_text_the_coverage_payload_counts_is_in_the_record() -> None:
    """/methodology calls these reviewed, so each one has to be recorded."""
    cards = _load(REPO / "web" / "public" / "data" / "qc-coverage.json")["cards"]
    counted = _counted_images(cards)
    assert counted
    assert counted <= set(_review()["card_ids"])


def test_the_helicopter_entry_caveats_each_argument_from_positions() -> None:
    text = (REPO / CASE_FINDS[0]).read_text(encoding="utf-8")
    leaning = [
        line
        for line in text.splitlines()
        if re.search(r"B006(?:/| at .* and | and )B007|B006/B007", line)
        and re.search(r"strongest|stabilized|transit", line)
    ]
    assert len(leaning) >= 4
    bare = [
        line[:80]
        for line in leaning
        if not re.search(r"vision model's (?:own )?readings", line)
        or not re.search(r"not confirmed by the Operator|Operator could not confirm", line)
    ]
    assert bare == []
    assert not re.search(r"examination establishes|this entry establishes|That established", text)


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
