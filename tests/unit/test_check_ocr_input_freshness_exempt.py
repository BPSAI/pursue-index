"""``--exempt-unverifiable-cards``: an exact list of card ids kept out of the unverifiable ceiling.

A tranche published before its OCR has new PDF cards with no ``meta.json`` yet. Only
those listed ids are kept out of ``--max-unverifiable``; every other card counts as before.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import check_ocr_input_freshness as gate  # noqa: E402

OLD, NEW = "a" * 64, "b" * 64
TRANCHE = ["1000000000000001", "1000000000000002", "1000000000000003"]
OTHER = ["2000000000000001", "2000000000000002"]
FRESH = "3000000000000001"


class Env:
    def __init__(self, root: Path, cards: list[str]) -> None:
        self.root = root
        self.data_root = root / "dataroot"
        (self.data_root / "ocr").mkdir(parents=True)
        self.manifest = root / "latest.json"
        self.registry = root / "registry.jsonl"
        self.dispositions = root / "byte-change-dispositions.jsonl"
        self.exempt = root / "exempt.txt"
        self.record = root / "rec.json"
        self.manifest.write_text(
            json.dumps({"cards": [{"card_id": c, "asset_type": "PDF"} for c in cards]})
        )
        self.registry.write_text("".join(
            json.dumps({"card_id": c, "byte_sha256": NEW, "current_key": f"{c}.pdf"}) + "\n"
            for c in cards
        ))

    def meta(self, card: str, sha: str) -> None:
        d = self.data_root / "ocr" / card
        d.mkdir(parents=True, exist_ok=True)
        (d / "meta.json").write_text(json.dumps({"pdf_sha256": sha}))

    def run(self, capsys, ceiling: int | None = 1, exempt: list[str] | None = None):
        argv = [
            "--manifest", str(self.manifest), "--registry", str(self.registry),
            "--dispositions", str(self.dispositions), "--data-root", str(self.data_root),
            "--record", str(self.record),
        ]
        if ceiling is not None:
            argv += ["--max-unverifiable", str(ceiling)]
        if exempt is not None:
            self.exempt.write_text("".join(f"{c}\n" for c in exempt))
            argv += ["--exempt-unverifiable-cards", str(self.exempt)]
        code = gate.main(argv)
        captured = capsys.readouterr()
        return code, captured.out + captured.err


def test_exempt_tranche_cards_do_not_count_toward_the_ceiling(tmp_path, capsys):
    env = Env(tmp_path, TRANCHE + OTHER[:1])
    code, out = env.run(capsys, ceiling=1, exempt=TRANCHE)
    assert code == 0, out
    assert "unverifiable provenance: 1" in out
    for card in TRANCHE:
        assert f"exempt unverifiable: {card} (no meta.json)" in out
    assert f"unverifiable provenance: {OTHER[0]} (no meta.json)" in out
    rec = json.loads(env.record.read_text())
    assert rec["unverifiable_provenance"]["count"] == 1
    assert rec["exempt_unverifiable"]["count"] == 3
    assert [c["card_id"] for c in rec["exempt_unverifiable"]["cards"]] == TRANCHE
    assert rec["exempt_unused"] == {"count": 0, "cards": []}


def test_stale_non_tranche_cards_still_fail_the_ceiling(tmp_path, capsys):
    env = Env(tmp_path, TRANCHE + OTHER)
    code, out = env.run(capsys, ceiling=1, exempt=TRANCHE)
    assert code == 1
    assert "unverifiable provenance count 2 exceeds the ceiling 1" in out
    assert "FAILED" in out


def test_exempt_card_with_a_sha_mismatch_still_fails(tmp_path, capsys):
    env = Env(tmp_path, TRANCHE)
    env.meta(TRANCHE[0], OLD)
    code, out = env.run(capsys, ceiling=5, exempt=TRANCHE)
    assert code == 1
    assert f"stale OCR input: {TRANCHE[0]} ocr={OLD} registry={NEW}" in out


def test_exempt_id_that_is_not_unverifiable_is_reported_unused(tmp_path, capsys):
    env = Env(tmp_path, [*TRANCHE, FRESH])
    env.meta(FRESH, NEW)
    code, out = env.run(capsys, ceiling=0, exempt=[*TRANCHE, FRESH])
    assert code == 0, out
    assert f"exempt id unused (not unverifiable): {FRESH}" in out
    rec = json.loads(env.record.read_text())
    assert rec["exempt_unused"] == {"count": 1, "cards": [FRESH]}
    assert rec["exempt_unverifiable"]["count"] == 3


def test_exempt_id_not_in_the_manifest_is_reported_unused(tmp_path, capsys):
    env = Env(tmp_path, TRANCHE)
    code, out = env.run(capsys, ceiling=0, exempt=[*TRANCHE, FRESH])
    assert code == 0, out
    assert f"exempt id unused (not unverifiable): {FRESH}" in out


@pytest.mark.parametrize("bad", ["ZZZZ", "1000000000000001x", "../etc/passwd", "1000000000000001 "])
def test_invalid_id_in_the_exempt_file_fails_closed(tmp_path, capsys, bad):
    env = Env(tmp_path, TRANCHE)
    code, out = env.run(capsys, ceiling=5, exempt=[TRANCHE[0], bad])
    assert code == 1
    assert "ERROR" in out and "invalid card_id" in out


def test_unreadable_exempt_file_fails_closed(tmp_path, capsys):
    env = Env(tmp_path, TRANCHE)
    code = gate.main([
        "--manifest", str(env.manifest), "--registry", str(env.registry),
        "--dispositions", str(env.dispositions), "--data-root", str(env.data_root),
        "--max-unverifiable", "5", "--exempt-unverifiable-cards", str(tmp_path / "missing.txt"),
    ])
    out = capsys.readouterr()
    assert code == 1
    assert "ERROR" in out.err and "missing.txt" in out.err


def test_no_flag_keeps_todays_output_and_record(tmp_path, capsys):
    env = Env(tmp_path, TRANCHE + OTHER)
    code, out = env.run(capsys, ceiling=1)
    assert code == 1
    assert "unverifiable provenance count 5 exceeds the ceiling 1" in out
    assert "exempt" not in out
    rec = json.loads(env.record.read_text())
    assert "exempt_unverifiable" not in rec and "exempt_unused" not in rec
    assert rec["unverifiable_provenance"]["count"] == 5


def _make_n_gate_line(*assignments: str) -> str:
    proc = subprocess.run(
        ["make", "-n", "ocr-input-freshness", *assignments], cwd=_REPO_ROOT,
        capture_output=True, text=True, check=False, timeout=60,
    )
    return next(ln for ln in proc.stdout.splitlines() if "check_ocr_input_freshness.py" in ln)


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_makefile_without_the_exempt_file_runs_todays_command():
    line = _make_n_gate_line()
    assert line.endswith(
        "scripts/check_ocr_input_freshness.py --record data/ocr-input-freshness.json "
        "--max-unverifiable 5 --max-unregistered-stale 2"
    )


@pytest.mark.skipif(shutil.which("make") is None, reason="make not installed")
def test_makefile_passes_the_exempt_file_when_set():
    line = _make_n_gate_line("OCR_EXEMPT_UNVERIFIABLE_FILE=tranche-new-pdf-cards.txt")
    assert "--max-unverifiable 5" in line
    assert line.endswith("--exempt-unverifiable-cards 'tranche-new-pdf-cards.txt'")
