"""Every card whose image description is called operator-reviewed is on record.

``data/vision-review-record.json`` says who reviewed which cards' descriptions
and when; the site links it wherever it makes the claim. A card added to the
observations index is covered by the claim there, so it must be reviewed and
recorded before this passes.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
RECORD = REPO / "data" / "vision-review-record.json"
OBSERVATIONS = REPO / "web" / "src" / "data" / "image-observations"
PAGES = REPO / "web" / "src" / "pages"
FINDS = REPO / "web" / "src" / "content" / "finds"
ANCHOR = "vision-review-record"
PLACEHOLDER = "YYYY-MM-DD"

_CLAIM = re.compile(r"operator[-\s]+(?:verified|reviewed)", re.IGNORECASE)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _reviews() -> list[dict]:
    return _load(RECORD)["reviews"]


def _claimed_cards() -> set[str]:
    index = _load(OBSERVATIONS / "index.json")
    claimed = {p.stem for p in OBSERVATIONS.glob("*.json") if _CLAIM.search(p.read_text("utf-8"))}
    claimed.discard("index")
    if _CLAIM.search(index["quarantine_policy"]):  # "Cards in this index have ..."
        claimed |= set(index["card_ids"])
    return claimed


def test_every_card_claimed_as_reviewed_is_in_the_record() -> None:
    claimed = _claimed_cards()
    assert claimed
    recorded = [card_id for review in _reviews() for card_id in review["card_ids"]]
    assert sorted(claimed - set(recorded)) == []
    assert sorted(set(recorded) - claimed) == []
    assert len(recorded) == len(set(recorded))


def test_every_review_names_the_operator_and_a_date() -> None:
    reviews = _reviews()
    assert reviews
    for review in reviews:
        assert review["reviewer"] == "Operator"
        if review["reviewed_on"] == PLACEHOLDER:
            pytest.xfail("reviewed_on is a placeholder: fill in the review date before publishing")
        assert date.fromisoformat(review["reviewed_on"]) <= date.today()


def test_every_page_that_makes_the_claim_links_the_record() -> None:
    claiming = [
        path
        for path in [*PAGES.rglob("*.astro"), *FINDS.glob("*.mdx")]
        if _CLAIM.search(path.read_text(encoding="utf-8"))
    ]
    assert {p.name for p in claiming} >= {"index.astro", "about.astro", "methodology.astro"}
    unlinked = [p.name for p in claiming if f"#{ANCHOR}" not in p.read_text(encoding="utf-8")]
    assert unlinked == []


def test_the_methodology_page_renders_the_record() -> None:
    source = (PAGES / "methodology.astro").read_text(encoding="utf-8")
    assert f'id="{ANCHOR}"' in source
    assert "data/vision-review-record.json" in source
