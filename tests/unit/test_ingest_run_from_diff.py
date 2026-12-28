"""``pursue ingest run --from-diff`` operator one-command path.

After a needs-review tranche clears the gate, the operator wants one command
that (a) computes the scoped work-list from the tranche-diff and (b) drives the
scoped download -> ocr -> embed stages -- with a ``--dry-run`` that
prints the work-list WITHOUT spending OCR/embed budget so the operator sees
exactly what will be processed before authorizing.

These tests monkeypatch the deep stage functions (``download_all`` / ``ocr_all``
/ ``embed_run``) -- mirroring ``test_cli_worklist.py`` -- so no network/NAS/SDK
is touched and the real ``--worklist`` scoping path is still exercised.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from pursue_index.cli.ingest_cli import ingest_app

runner = CliRunner()

_TRANCHE = "abc123def456" + "0" * 52


def _write_diff(diff_dir: Path, sha: str, new_content: list[dict]) -> Path:
    diff_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "summary": {"new_content": len(new_content)},
        "renames_confirmed": [],
        "new_content": new_content,
        "quarantined": [],
        "restored_unchanged": [],
        "restored_modified": [],
        "field_only_changes": [],
    }
    p = diff_dir / f"tranche-diff-{sha[:12]}.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    return p


def _ids(path: Path) -> list[str]:
    """Card_ids from a worklist, dropping the ``# tranche:`` header, blank
    lines, and each row's trailing ``\\treason`` tag."""
    return [
        ln.strip().split()[0]
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]


def _new_content_two_cards() -> list[dict]:
    return [
        {"new_card_id": "00000000000000a1", "title": "X", "asset_url": "https://x/a.pdf"},
        {"new_card_id": "00000000000000a2", "title": "Y", "asset_url": "https://x/b.pdf"},
    ]


def _patch_gate_and_promote(monkeypatch, snapshot: Path) -> None:
    """Approve the tranche + stub snapshot resolution/promotion (no FS mirrors).

    Gate + promote now live in ``ingest_promote`` (R7C.2 / #169), not
    ``ingest_cli`` — patch the names where ``run_cmd`` actually looks them up.
    """
    monkeypatch.setattr(
        "pursue_index.cli.ingest_promote.is_tranche_approved", lambda *a, **k: True
    )
    monkeypatch.setattr(
        "pursue_index.cli.ingest_promote.locate_snapshot", lambda *a, **k: snapshot
    )
    monkeypatch.setattr(
        "pursue_index.cli.ingest_promote.promote_snapshot", lambda *a, **k: []
    )


def _patch_stage_executors(monkeypatch, seen: dict) -> None:
    """Capture the manifest card-ids / only_cards each scoped stage receives."""

    async def fake_download_all(m, **_kw):
        seen.setdefault("download", []).append([c.card_id for c in m.cards])
        return []

    async def fake_ocr_all(m, **kwargs):
        seen.setdefault("ocr", []).append([c.card_id for c in m.cards])
        return None

    def fake_embed_run(**kwargs):
        seen.setdefault("embed", []).append(kwargs.get("only_cards"))
        seen.setdefault("embed_cost_cap", []).append(kwargs.get("cost_cap_usd"))
        return SimpleNamespace(embedded=0, skipped=0, total_tokens=0, cards_seen=0, spent_usd=0.0)

    monkeypatch.setattr(
        "pursue_index.download.downloader.download_all", fake_download_all
    )
    monkeypatch.setattr("pursue_index.ocr.pipeline.ocr_all", fake_ocr_all)
    monkeypatch.setattr("pursue_index.cli.embed_cli._make_embedder", lambda *a, **k: object())
    monkeypatch.setattr("pursue_index.embed.pipeline.embed_run", fake_embed_run)


def _write_manifest(tmp_path: Path) -> Path:
    """A deployed manifest superset (the scoped run must subset it to the diff)."""
    from datetime import UTC, datetime

    from pursue_index.scrape.manifest import save_manifest
    from pursue_index.scrape.types import CardMetadata, Manifest

    cards = [
        CardMetadata(card_id=cid, title="t", asset_type="PDF", agency="a")
        for cid in ["00000000000000a1", "00000000000000a2", "00000000000000b0"]
    ]
    m = Manifest(
        source_url="https://example.com/data.csv",
        fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
        # Matches _TRANCHE: a real `promote_snapshot` would copy the
        # snapshot (whose own csv_sha256 is this tranche's sha) onto this
        # path, so the worklist header (now computed from the tranche, not
        # read back from the manifest -- R7C.2 / #169) stays consistent
        # with what the downstream stage executors validate against.
        csv_sha256=_TRANCHE,
        cards=cards,
    )
    p = tmp_path / "latest.json"
    save_manifest(m, p)
    return p


def _common_args(diff_dir: Path, manifest: Path, snapshot: Path) -> list[str]:
    return [
        "run",
        "--tranche",
        _TRANCHE,
        "--diff-dir",
        str(diff_dir),
        "--manifest",
        str(manifest),
    ]


def _operated(monkeypatch) -> list[str]:
    """Set the operated OCR env key + return the operated OCR flags.

    The --from-diff spend path now enforces preflight_ocr, so a spend test must
    present the operated config, a cost cap and an ANTHROPIC_API_KEY.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("VOYAGE_API_KEY", "test-key")  # the embed preflight reads its source
    return ["--engine", "llm-dots", "--concurrency", "8", "--ocr-budget-usd", "5",
            "--approval", "https://github.com/BPSAI/pursue-index/issues/1#issuecomment-1"]


def test_dry_run_writes_worklist_and_runs_no_stage(tmp_path, monkeypatch) -> None:
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _new_content_two_cards())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot),
         "--from-diff", "--dry-run", "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output
    assert "00000000000000a1" in res.output
    assert "00000000000000a2" in res.output
    # dry-run MATERIALIZES the worklist (credential-free) so a
    # later separately-invoked OCR step consumes the right card set...
    assert worklist.exists()
    assert _ids(worklist) == ["00000000000000a1", "00000000000000a2"]
    # ...but no stage may run under --dry-run.
    assert seen == {}


@pytest.mark.usefixtures("pursue_data_root")
def test_from_diff_refuses_spend_when_engine_not_operated(tmp_path, monkeypatch) -> None:
    """A non-dry --from-diff with a retired engine must refuse
    BEFORE any stage runs (verify-before-spend), even with a key present."""
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _new_content_two_cards())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.delenv("PURSUE_OCR_ENGINE", raising=False)
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot), "--from-diff",
         "--engine", "tesseract", "--concurrency", "8",
         "--worklist", str(tmp_path / "wl.txt")],
    )
    assert res.exit_code == 1, res.output
    assert "refusing to spend" in res.output.lower()
    assert seen == {}  # no download/ocr/embed ran


@pytest.mark.usefixtures("pursue_data_root")
def test_non_dry_writes_worklist_and_runs_scoped_stages(tmp_path, monkeypatch) -> None:
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _new_content_two_cards())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot), "--from-diff",
         *_operated(monkeypatch), "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output

    # Worklist file written with exactly the scoped card_ids.
    assert worklist.exists()
    assert _ids(worklist) == ["00000000000000a1", "00000000000000a2"]

    # Each stage ran exactly once, scoped to the worklist (oldcard excluded).
    assert seen["download"] == [["00000000000000a1", "00000000000000a2"]]
    assert seen["ocr"] == [["00000000000000a1", "00000000000000a2"]]
    assert seen["embed"] == [{"00000000000000a1", "00000000000000a2"}]


@pytest.mark.usefixtures("pursue_data_root")
def test_non_dry_metadata_only_runs_no_stage(tmp_path, monkeypatch) -> None:
    """A metadata-only tranche has an empty work-list: nothing to OCR/embed."""
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, [])
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot), "--from-diff", "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output
    assert seen == {}


@pytest.mark.usefixtures("pursue_data_root")
def test_metadata_only_tranche_clears_a_prior_tranches_stale_worklist(tmp_path, monkeypatch) -> None:
    """A metadata-only tranche must still rewrite the PDF worklist (empty) --
    a prior tranche's ids must never survive into this one's scope (R7C.1 /
    #168: this is exactly what let a stale `ocr --force` run reuse last
    tranche's work-list)."""
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, [])
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    worklist.write_text("# tranche: some-older-tranche\noldcard1\toldcard2\n")
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot), "--from-diff", "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output
    assert seen == {}
    # The prior tranche's ids are gone; the header now names this run's own
    # tranche sha (R7C.2 / #169: computed from the diff/--tranche, not read
    # back from the manifest -- which a dry run must never touch anyway).
    assert _ids(worklist) == []
    from pursue_index.cli.worklist import worklist_header_tranche

    assert worklist_header_tranche(worklist) == _TRANCHE


@pytest.mark.usefixtures("pursue_data_root")
def test_cost_cap_defaults_to_embed_default(tmp_path, monkeypatch) -> None:
    """Without --cost-cap-usd, the embed stage gets embed_cli's own default
    (sourced from _OPT_COST_CAP, not a divergent hardcode)."""
    from pursue_index.cli import ingest_stages

    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _new_content_two_cards())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot), "--from-diff",
         *_operated(monkeypatch), "--worklist", str(tmp_path / "wl.txt")],
    )
    assert res.exit_code == 0, res.output
    assert seen["embed_cost_cap"] == [ingest_stages.EMBED_DEFAULT_CAP_USD]


@pytest.mark.usefixtures("pursue_data_root")
def test_cost_cap_override_threads_to_embed(tmp_path, monkeypatch) -> None:
    """--cost-cap-usd is the operator escape hatch for a large tranche; it must
    reach the embed stage."""
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _new_content_two_cards())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot), "--from-diff",
         *_operated(monkeypatch),
         "--worklist", str(tmp_path / "wl.txt"), "--cost-cap-usd", "50"],
    )
    assert res.exit_code == 0, res.output
    assert seen["embed_cost_cap"] == [50.0]


# --- A/V worklist handling ---


def _new_content_mixed() -> list[dict]:
    """2 PDF, 2 VID, 1 AUD for mixed PDF/A/V testing."""
    return [
        {"new_card_id": "00000000000000c1", "title": "PDF 1", "asset_url": "https://x/a.pdf", "asset_type": "PDF", "release_date": "2026-03-15"},
        {"new_card_id": "00000000000000c2", "title": "PDF 2", "asset_url": "https://x/b.pdf", "asset_type": "PDF", "release_date": "2026-03-15"},
        {"new_card_id": "00000000000000d1", "title": "Video 1", "asset_url": "https://x/a.mp4", "asset_type": "VID", "release_date": "2026-03-15"},
        {"new_card_id": "00000000000000d2", "title": "Video 2", "asset_url": "https://x/b.mp4", "asset_type": "VID", "release_date": "2026-03-15"},
        {"new_card_id": "00000000000000e1", "title": "Audio 1", "asset_url": "https://x/a.mp3", "asset_type": "AUD", "release_date": "2026-03-15"},
    ]


def test_dry_run_writes_both_pdf_and_av_worklists(tmp_path, monkeypatch) -> None:
    """--dry-run with mixed PDF/A/V content writes both worklist.txt and worklist-av.txt."""
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _new_content_mixed())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot),
         "--from-diff", "--dry-run", "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output

    # Check PDF worklist
    assert worklist.exists(), f"PDF worklist not created at {worklist}"
    pdf_lines = _ids(worklist)
    assert pdf_lines == ["00000000000000c1", "00000000000000c2"], f"Expected ['pdf1', 'pdf2'], got {pdf_lines}"

    # Check A/V worklist
    av_worklist = worklist.parent / "worklist-av.txt"
    assert av_worklist.exists(), f"A/V worklist not created at {av_worklist}"
    av_lines = _ids(av_worklist)
    assert av_lines == ["00000000000000d1", "00000000000000d2", "00000000000000e1"], f"Expected ['vid1', 'vid2', 'aud1'], got {av_lines}"

    # No stages ran
    assert seen == {}


def test_dry_run_pdf_only_no_av_worklist(tmp_path, monkeypatch) -> None:
    """--dry-run with PDF-only content writes only worklist.txt, not worklist-av.txt."""
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _new_content_two_cards())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot),
         "--from-diff", "--dry-run", "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output

    # Check PDF worklist exists
    assert worklist.exists()
    assert _ids(worklist) == ["00000000000000a1", "00000000000000a2"]

    # A/V worklist should NOT exist
    av_worklist = worklist.parent / "worklist-av.txt"
    assert not av_worklist.exists(), f"A/V worklist should not exist, but found at {av_worklist}"


def test_dry_run_av_only_writes_empty_pdf_worklist(tmp_path, monkeypatch) -> None:
    """--dry-run with A/V-only content writes worklist-av.txt and an empty worklist.txt."""
    diff_dir = tmp_path / "plans"
    av_only = [
        {"new_card_id": "00000000000000d1", "title": "Video 1", "asset_url": "https://x/a.mp4", "asset_type": "VID", "release_date": "2026-03-15"},
        {"new_card_id": "00000000000000e1", "title": "Audio 1", "asset_url": "https://x/a.mp3", "asset_type": "AUD", "release_date": "2026-03-15"},
    ]
    _write_diff(diff_dir, _TRANCHE, av_only)
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot),
         "--from-diff", "--dry-run", "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output

    # PDF worklist is written empty, so a stale one can never be picked up
    assert worklist.exists()
    assert _ids(worklist) == []

    # A/V worklist should exist
    av_worklist = worklist.parent / "worklist-av.txt"
    assert av_worklist.exists(), f"A/V worklist not created at {av_worklist}"
    av_lines = [
        ln.strip()
        for ln in av_worklist.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    assert av_lines == ["00000000000000d1", "00000000000000e1"]


def _av_only_content() -> list[dict]:
    return [
        {"new_card_id": "00000000000000d1", "title": "V", "asset_url": "https://x/a.mp4", "asset_type": "VID", "release_date": "3/15/26"},
        {"new_card_id": "00000000000000e1", "title": "A", "asset_url": "https://x/a.mp3", "asset_type": "AUD", "release_date": "4/2/26"},
    ]


@pytest.mark.usefixtures("pursue_data_root")
def test_non_dry_av_only_tranche_skips_pdf_stages_and_writes_empty_worklist(
    tmp_path, monkeypatch
) -> None:
    diff_dir = tmp_path / "plans"
    _write_diff(diff_dir, _TRANCHE, _av_only_content())
    snapshot = tmp_path / "snap.json"
    snapshot.write_text("{}", encoding="utf-8")
    manifest = _write_manifest(tmp_path)
    worklist = tmp_path / "worklist.txt"
    # A stale list from an earlier tranche must not survive.
    worklist.write_text("oldcard\n", encoding="utf-8")
    _patch_gate_and_promote(monkeypatch, snapshot)
    seen: dict = {}
    _patch_stage_executors(monkeypatch, seen)
    # No operated env: the OCR preflight must not even run without PDF cards.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("PURSUE_OCR_ENGINE", raising=False)

    res = runner.invoke(
        ingest_app,
        [*_common_args(diff_dir, manifest, snapshot), "--from-diff",
         "--worklist", str(worklist)],
    )
    assert res.exit_code == 0, res.output

    assert seen == {}  # no download / ocr / embed
    assert _ids(worklist) == []
    assert _ids(tmp_path / "worklist-av.txt") == ["00000000000000d1", "00000000000000e1"]
    assert "0 PDF/IMG cards — PDF stages skipped" in res.output
    assert "pursue av-fetch run --release-date 3/15/26" in res.output
    assert "pursue av-fetch run --release-date 4/2/26" in res.output


def test_av_worklist_name_is_derived_without_string_replace(tmp_path) -> None:
    from pursue_index.cli.ingest_from_diff import write_worklist_file

    write_worklist_file(tmp_path / "wl.txt.d" / "list.txt", ["a" * 16], "t" * 12, suffix="-av")
    write_worklist_file(tmp_path / "plain", ["b" * 16], "t" * 12, suffix="-av")
    assert (tmp_path / "wl.txt.d" / "list-av.txt").exists()
    assert (tmp_path / "plain-av").exists()
    assert not (tmp_path / "plain").exists()
