"""`pursue storage verify` — thin CLI over verify_storage_contract."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.config import settings

runner = CliRunner()

# PURSUE_DATA_ROOT is filled in per test: verify now stats it, so it must exist.
_OK_ENV = {
    "R2_ACCOUNT_ID": "acct-primary",
    "R2_ACCESS_KEY_ID": "ak",
    "R2_SECRET_ACCESS_KEY": "sk",
    "BACKUP_R2_ACCOUNT_ID": "acct-backup",
    "BACKUP_R2_ACCESS_KEY_ID": "bak",
    "BACKUP_R2_SECRET_ACCESS_KEY": "bsk",
    "BACKUP_R2_BUCKET": "pursue-pdfs-backup",
}


def _configure(monkeypatch, data_root: Path) -> None:
    for k, v in _OK_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("PURSUE_DATA_ROOT", str(data_root))


def test_verify_exit_zero_when_all_tiers_configured(monkeypatch, tmp_path) -> None:
    _configure(monkeypatch, tmp_path)
    res = runner.invoke(app, ["storage", "verify"])
    assert res.exit_code == 0, res.output
    assert "pursue-pdfs-backup" in res.output


def test_verify_exit_zero_with_warn_when_backup_tier_missing(monkeypatch, tmp_path) -> None:
    _configure(monkeypatch, tmp_path)
    monkeypatch.delenv("BACKUP_R2_ACCESS_KEY_ID", raising=False)
    res = runner.invoke(app, ["storage", "verify"])
    assert res.exit_code == 0, res.output
    assert "MISSING" in res.output
    warn = [ln for ln in res.output.splitlines() if ln.startswith("WARN:")]
    assert len(warn) == 1, res.output
    assert "backup" in warn[0].lower() and "not a ship blocker" in warn[0]
    # The summary must not claim every tier is configured.
    assert "**All tiers configured:** NO" in res.output
    assert "**Ship-blocking tiers configured:** yes" in res.output


def test_verify_exit_nonzero_when_primary_tier_missing(monkeypatch, tmp_path) -> None:
    _configure(monkeypatch, tmp_path)
    monkeypatch.delenv("R2_ACCESS_KEY_ID", raising=False)
    res = runner.invoke(app, ["storage", "verify"])
    assert res.exit_code == 1, res.output
    assert "**Ship-blocking tiers configured:** NO" in res.output


def test_verify_warns_on_same_account_backup(monkeypatch, tmp_path) -> None:
    _configure(monkeypatch, tmp_path)
    monkeypatch.setenv("BACKUP_R2_ACCOUNT_ID", "acct-primary")
    res = runner.invoke(app, ["storage", "verify"])
    # Same-account is a warning, not a hard failure — still exit 0.
    assert res.exit_code == 0, res.output
    assert "WARNING" in res.output
    assert "not disaster recovery" in res.output.lower()


# --- PDF r2-mirror CLI (mirror-pdfs / verify-mirror) ---------------------

_PDF = b"%PDF-1.4 cli fixture\n%%EOF\n"
_PDF_SHA = hashlib.sha256(_PDF).hexdigest()


_CARD = "a0b1c2d3e4f5a6b7"


def _seed(root: Path, card_id: str) -> None:
    ocr = root / "ocr" / card_id
    ocr.mkdir(parents=True, exist_ok=True)
    (ocr / "meta.json").write_text(json.dumps({"pdf_sha256": _PDF_SHA}))
    pdfs = root / "pdfs" / card_id
    pdfs.mkdir(parents=True, exist_ok=True)
    (pdfs / "doc.pdf").write_bytes(_PDF)


def _worklist(root: Path, *card_ids: str) -> Path:
    """Write a worklist tagged with the *real* promoted manifest's tranche sha.

    ``mirror-pdfs``/``verify-mirror`` load ``settings.manifests_dir /
    "latest.json"`` directly (not a ``--manifest`` flag), so the worklist
    header must name that committed manifest's ``csv_sha256`` to pass the
    tranche-header gate — a fixed/invented sha would go stale at the next
    Release promotion.
    """
    promoted_sha = json.loads(
        (settings.manifests_dir / "latest.json").read_text(encoding="utf-8")
    )["csv_sha256"]
    wl = root / "worklist.txt"
    wl.write_text(f"# tranche: {promoted_sha}\n" + "\n".join(card_ids) + "\n")
    return wl


def test_mirror_pdfs_then_verify_mirror_roundtrip(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    _seed(tmp_path, _CARD)
    wl = _worklist(tmp_path, _CARD)

    m = runner.invoke(app, ["storage", "mirror-pdfs", "--worklist", str(wl)])
    assert m.exit_code == 0, m.output
    assert (tmp_path / "r2-mirror" / "archive" / f"{_PDF_SHA}.pdf").is_file()

    v = runner.invoke(app, ["storage", "verify-mirror", "--worklist", str(wl)])
    assert v.exit_code == 0, v.output


def test_verify_mirror_exit_nonzero_when_missing(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    _seed(tmp_path, _CARD)  # OCR ran, but mirror never staged
    wl = _worklist(tmp_path, _CARD)
    v = runner.invoke(app, ["storage", "verify-mirror", "--worklist", str(wl)])
    assert v.exit_code == 1, v.output
    assert "MISSING" in v.output


def test_a_worklist_card_id_that_is_not_16_hex_is_refused(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_root", tmp_path)
    wl = _worklist(tmp_path, "../../outside")
    for verb in ("mirror-pdfs", "verify-mirror"):
        result = runner.invoke(app, ["storage", verb, "--worklist", str(wl)])
        assert result.exit_code == 2, result.output
        assert "invalid card_id" in result.output
