"""The /methodology totals leave a stale card's pages out, from real data.

``build_qc_coverage`` drops a stale card from the payload it writes, so the
published ``qc-coverage.json`` never lists a stale card. The web side must
find the stale set from what the builder does publish (bundle ids that are
not ``judged``/``partially_judged``). This runs the real builder over a
bundle holding a stale card, then the real TS helpers over its output.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pursue_index.vendor.judged_pages_digest import judged_pages_digest, page_sha256

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_qc_coverage  # type: ignore[import-not-found] # noqa: E402

TS = REPO_ROOT / "web" / "src" / "lib" / "clean-qc-coverage.ts"
_TEXT = {"ok": ["a", "b", "c"], "stale": ["d", "e"]}


def _build(tmp_path: Path) -> tuple[dict, list[dict]]:
    pages = [{"card_id": c, "page": i + 1, "text": t}
             for c, texts in _TEXT.items() for i, t in enumerate(texts)]
    shas = {c: {i + 1: page_sha256(t) for i, t in enumerate(ts)} for c, ts in _TEXT.items()}
    bundle_cards = [{"card_id": c, "page_count": len(ts),
                     "judged_pages_digest": judged_pages_digest(shas[c].items())}
                    for c, ts in _TEXT.items()]
    # The stale card's page 1 was re-OCR'd after the sweep: its sha moved.
    cleaned = [{"card_id": c, "page": p, "source_page_sha256":
                page_sha256("re-OCR'd") if (c, p) == ("stale", 1) else sha}
               for c, per in shas.items() for p, sha in per.items()]
    files = {
        "manifest": {"csv_sha256": "c" * 64, "fetched_at": "2026-09-01T00:00:00+00:00",
                     "cards": [{"card_id": c, "asset_type": "PDF"} for c in _TEXT]},
        "bundle": {"bundle_schema_version": 1, "generated_at": "2026-09-02T00:00:00+00:00",
                   "runner_version": "0.2.0", "judge_model": "j", "cards": bundle_cards},
        "pages": pages,
        "cleaned": {"pages": cleaned},
        "observations": {"card_ids": []},
    }
    for name, doc in files.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(doc))
    stale: list[str] = []
    doc = build_qc_coverage.build(
        manifest_path=tmp_path / "manifest.json", bundle_path=tmp_path / "bundle.json",
        pages_path=tmp_path / "pages.json", pages_cleaned_path=tmp_path / "cleaned.json",
        observations_path=tmp_path / "observations.json", out_path=tmp_path / "out.json",
        stale_out=stale,
    )
    assert stale == ["stale"]
    return json.loads((tmp_path / "out.json").read_text()), bundle_cards


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_methodology_totals_exclude_a_stale_card_from_the_builders_output(tmp_path: Path) -> None:
    published, bundle_cards = _build(tmp_path)
    assert all(c["status"] != "stale" for c in published["cards"])  # the shape production has
    script = f"""
import {{ staleCardIds, withoutStaleCards }} from {json.dumps(TS.as_uri())};
const published = {json.dumps(published)};
const cards = {json.dumps(bundle_cards)};
const stale = staleCardIds(cards, published.cards);
const out = withoutStaleCards({{ total_pages: 5, judge_ok: 3, operator_review: 2 }}, cards, stale);
console.log(JSON.stringify({{ stale: [...stale], total: out.total_pages }}));
"""
    run = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        capture_output=True, text=True, check=False, timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) == {"stale": ["stale"], "total": 3}
