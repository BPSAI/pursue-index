"""A described card's QC status follows the Operator's review record.

``operator_reviewed_vision`` for a card in ``data/vision-review-record.json``,
with the exception on the cards it covers; ``unverified_vision`` for a
description nobody recorded a review of.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from pursue_index.clean.qc.coverage import build_coverage
from pursue_index.page_text import OBSERVATIONS_HEADER, RETICLE_EXCEPTION
from tests.support.payload_specs_qc import qc_keys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_qc_coverage  # type: ignore[import-not-found] # noqa: E402

TEXT = f"{OBSERVATIONS_HEADER}, m]]\n\nA photograph."
KINDS = {
    "excepted": "IMG",
    "reviewed": "IMG",
    "unrecorded": "IMG",
    "video": "VID",
    "judged-ocr": "PDF",
    "judged-vision": "PDF",
    "unjudged-pdf": "PDF",
}
MANIFEST = {
    "csv_sha256": "c" * 64,
    "fetched_at": "2026-09-01T00:00:00+00:00",
    "cards": [{"card_id": c, "asset_type": k} for c, k in KINDS.items()],
}
BUNDLE = {
    "bundle_schema_version": 1,
    "generated_at": "2026-09-02T00:00:00+00:00",
    "runner_version": "0.2.0",
    "judge_model": "judge-x",
    "cards": [{"card_id": c, "page_count": 1} for c in ("judged-ocr", "judged-vision")],
}
OCR_CARDS = {"judged-ocr", "unjudged-pdf"}
PAGES = [{"card_id": c, "page": 1, "text": "OCR" if c in OCR_CARDS else TEXT} for c in KINDS]
INDEX = {"card_ids": list(KINDS)}
EXCEPTED = ["excepted", "judged-ocr", "judged-vision"]
RECORD = {
    "reviews": [
        {
            "card_ids": [*EXCEPTED, "reviewed", "unjudged-pdf"],
            "exceptions": [{"subject": "reticle positions", "card_ids": EXCEPTED}],
        }
    ]
}
EXPECTED = {
    "excepted": "operator_reviewed_vision",
    "reviewed": "operator_reviewed_vision",
    "unrecorded": "unverified_vision",
    "video": "unverified_vision",
    "judged-ocr": "judged",
    "judged-vision": "judged",
    "unjudged-pdf": "unverified_other",
}


def _coverage(record: dict) -> dict:
    text = {(c, 1): TEXT for c in KINDS}
    return build_coverage(MANIFEST, BUNDLE, PAGES, INDEX, text, review_record=record)


def test_the_status_follows_the_record() -> None:
    doc = _coverage(RECORD)
    assert {c["card_id"]: c["status"] for c in doc["cards"]} == EXPECTED
    assert doc["status_counts"]["operator_reviewed_vision"] == 2
    assert doc["status_counts"]["unverified_vision"] == 2
    assert doc["schema_version"] == 2


def test_the_exception_is_on_the_cards_that_publish_an_excepted_description() -> None:
    """``judged-ocr`` publishes its OCR, which holds none of the model's readings."""
    carried = {c["card_id"]: c.get("review_exception") for c in _coverage(RECORD)["cards"]}
    assert {c: e for c, e in carried.items() if e} == {
        "excepted": RETICLE_EXCEPTION,
        "judged-vision": RETICLE_EXCEPTION,
    }


def test_the_gate_compares_the_exception_and_the_schema() -> None:
    fresh = _coverage(RECORD)
    for edit in (
        lambda doc: next(c for c in doc["cards"] if c["card_id"] == "excepted").pop("review_exception"),
        lambda doc: doc.update(schema_version=1),
    ):
        doc = json.loads(json.dumps(fresh))
        edit(doc)
        assert qc_keys(doc) != qc_keys(fresh)


def test_the_gate_script_reads_the_record_and_accepts_the_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "obs").mkdir()
    docs = {
        "data/vision-review-record.json": RECORD,
        "manifest.json": MANIFEST,
        "bundle.json": BUNDLE,
        "pages.json": PAGES,
        "obs/index.json": INDEX,
        **{f"obs/{c}.json": {"pages": [{"page": 1, "description": "A photograph."}]} for c in KINDS},
    }
    for name, doc in docs.items():
        (tmp_path / name).write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setenv("PURSUE_REPO_ROOT", str(tmp_path))
    argv = ["build_qc_coverage.py"]
    for flag, name in (
        ("manifest", "manifest.json"), ("bundle", "bundle.json"), ("pages", "pages.json"),
        ("observations", "obs/index.json"), ("pages-cleaned", "absent.json"),
        ("asr-diff-bundle", "absent.json"), ("out", "out.json"),
    ):
        argv += [f"--{flag}", str(tmp_path / name)]
    monkeypatch.setattr(sys, "argv", argv)
    assert build_qc_coverage.main() == 0
    assert "operator_reviewed_vision 2" in capsys.readouterr().out
    doc = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert {c["card_id"]: c["status"] for c in doc["cards"]} == EXPECTED
