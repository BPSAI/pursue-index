"""The card-provenance payload: its coverage spec, its build wiring, and the
values it must share with the pipeline code."""

from __future__ import annotations

import copy
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from pursue_index.claim_precedence import POSITIVE_TIER_PRECEDENCE
from pursue_index.config.settings import Settings
from pursue_index.page_text import OBSERVATIONS_HEADER
from pursue_index.provenance import DateBasis
from pursue_index.resolved_claim import ResolutionSource
from tests.support.payload_coverage import evaluate
from tests.support.payload_specs import MANIFEST, spec_for
from tests.support.payload_specs_provenance import (
    CARD_PROVENANCE,
    ERA_BUCKETS,
    IDENTIFIER_CLAIMS,
    NTRS_CLAIMS,
    TIER0_CLAIMS,
)

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
BUILDER_PARTS = ("_card_provenance_claims.mjs", "_card_provenance_sources.mjs")

_CSV = "a" * 64
_DOCS: dict[str, Any] = {
    MANIFEST: {"csv_sha256": _CSV, "cards": [{"card_id": "a"}, {"card_id": "a"}, {"card_id": "b"}]},
    TIER0_CLAIMS: {
        "csv_sha256": _CSV,
        "claims": [{"row_key": "a#1", "tier": "previously_released_in_part"}],
    },
    IDENTIFIER_CLAIMS: {"csv_sha256": _CSV, "claims": []},
    NTRS_CLAIMS: {"csv_sha256": _CSV, "claims": []},
    ERA_BUCKETS: {"csv_sha256": _CSV, "cards": [{"row_key": k} for k in ("a#0", "a#1", "b#0")]},
    CARD_PROVENANCE: {
        "cards": {
            "a": {"claim_status": "claim", "claim": {"tier": "previously_released_in_part"}},
            "b": {"claim_status": "no_claim", "claim": None},
        }
    },
}


def _run(docs: dict[str, Any]):
    return evaluate(spec_for(CARD_PROVENANCE), lambda rel: docs[rel])


def test_a_current_payload_passes() -> None:
    assert _run(_DOCS).ok


def test_a_missing_card_fails() -> None:
    docs = copy.deepcopy(_DOCS)
    del docs[CARD_PROVENANCE]["cards"]["b"]
    assert _run(docs).missing == [("b", "no_claim")]


def test_a_card_that_left_the_manifest_fails() -> None:
    docs = copy.deepcopy(_DOCS)
    docs[MANIFEST]["cards"].pop()
    assert _run(docs).extra == [("b", "no_claim")]


def test_a_dropped_claim_fails() -> None:
    docs = copy.deepcopy(_DOCS)
    docs[CARD_PROVENANCE]["cards"]["a"] = {"claim_status": "no_claim", "claim": None}
    assert not _run(docs).ok


def test_artifacts_from_another_manifest_revision_read_as_not_processed() -> None:
    docs = copy.deepcopy(_DOCS)
    docs[MANIFEST]["csv_sha256"] = "b" * 64
    assert ("b", "not_processed") in _run(docs).missing


# ---- values shared with the pipeline code ----


def _builder_source() -> str:
    return "\n".join((WEB / "scripts" / name).read_text(encoding="utf-8") for name in BUILDER_PARTS)


def test_the_ocr_model_is_the_one_the_pipeline_pins() -> None:
    model = Settings.model_fields["ocr_llm_model"].default
    assert f'export const OCR_LLM_MODEL = "{model}";' in _builder_source()


def test_the_vision_marker_is_the_one_the_pipeline_writes() -> None:
    assert f'export const OBSERVATIONS_HEADER = "{OBSERVATIONS_HEADER}";' in _builder_source()


def test_the_tier_precedence_is_the_pipelines() -> None:
    listed = re.search(r"export const TIER_PRECEDENCE = \[(.*?)\];", _builder_source(), re.S)
    assert listed is not None
    assert re.findall(r'"(\w+)"', listed.group(1)) == [t.value for t in POSITIVE_TIER_PRECEDENCE]


@pytest.mark.parametrize(
    ("table", "values"),
    [
        ("DATE_BASIS_LABELS", [b.value for b in DateBasis]),
        ("TIER_LABELS", [t.value for t in POSITIVE_TIER_PRECEDENCE]),
        ("CLAIM_SOURCE_LABELS", [s.value for s in ResolutionSource if s is not ResolutionSource.SEARCH_SNIPPET]),
    ],
)
def test_every_value_the_claim_model_allows_has_a_label(table: str, values: list[str]) -> None:
    lib = (WEB / "src" / "lib" / "card-provenance.ts").read_text(encoding="utf-8")
    body = re.search(rf"export const {table}[^=]*= \{{(.*?)\n\}};", lib, re.S)
    assert body is not None, table
    assert re.findall(r"^  (\w+):", body.group(1), re.M) == values


# ---- build wiring ----


def _recipe() -> list[str]:
    out = subprocess.run(
        ["make", "-C", str(ROOT), "-n", "rebuild-derivatives", "PYTHON=python3"],
        capture_output=True, text=True, timeout=60, check=True,
    )
    return out.stdout.splitlines()


def test_rebuild_derivatives_builds_it_after_everything_it_reads() -> None:
    lines = _recipe()

    def at(needle: str) -> int:
        (found,) = [i for i, ln in enumerate(lines) if needle in ln]
        return found

    built = at("build_card_provenance.mjs")
    claims = [at(f"pursue_index.{m}") for m in ("tier0_sweep", "identifier_resolver", "ntrs_carry", "era_bucketing")]
    assert claims == sorted(claims)
    assert max(*claims, at("build_byte_history.mjs"), at("build_search_data.py"), at("build_pages_cleaned.py")) < built
    assert built < at("build_cards_summary.mjs")


def test_every_site_build_refreshes_it() -> None:
    scripts = json.loads((WEB / "package.json").read_text(encoding="utf-8"))["scripts"]
    steps = scripts["prebuild"].split(" && ")
    order = [steps.index(f"node scripts/{s}.mjs")
             for s in ("build_byte_history", "build_card_provenance", "build_cards_summary")]
    assert order == sorted(order)


def test_the_release_gate_runs_its_tests() -> None:
    from tests.support.gate_runner import plan_module

    gp = plan_module()
    # release-gate runs the registry's rows through scripts/run_gates.py.
    cmds = [g.cmd for g in gp.plan(gp.load(), "release-gate", "block")]
    assert "cd web && npm run test:card-provenance" in cmds
    gate = (ROOT / ".github" / "workflows" / "release-gate.yml").read_text(encoding="utf-8")
    scripts = json.loads((WEB / "package.json").read_text(encoding="utf-8"))["scripts"]
    assert "npm run test:card-provenance" in scripts["test"]
    for path in ("web/scripts/build_card_provenance.mjs", "data/provenance/**"):
        assert f'- "{path}"' in gate, path
