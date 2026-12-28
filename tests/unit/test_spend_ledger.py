# ruff: noqa: F811
"""The spend ledger: each paid run appends one row; a refused run appends none.

Fakes only: an in-memory keyring, monkeypatched env, fake adapters and clients.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.config import paid_run
from tests.unit.test_paid_run import (  # noqa: F401  (embed_fakes is a fixture)
    OK_URL,
    SENTINEL,
    _embed,
    _keyring,
    _Summary,
    _tx_setup,
    embed_fakes,
)

runner = CliRunner()

# --- spend ledger ------------------------------------------------------------

LEDGER_KEYS = [
    "ts", "what", "tranche", "usd_meter", "usd_bill_est",
    "cap_usd", "approval", "key_source", "tool",
]


@pytest.fixture
def ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from pursue_index.config import settings

    path = tmp_path / "ledger" / "spend-ledger.jsonl"
    monkeypatch.setattr(settings, "spend_ledger_path", path)
    return path


def _rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_ledger_path_defaults_under_data_root_and_env_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pursue_index.cli.spend_record import ledger_path
    from pursue_index.config import settings
    from pursue_index.config.settings import Settings

    monkeypatch.setenv("PURSUE_DATA_ROOT", str(tmp_path))
    monkeypatch.delenv("PURSUE_SPEND_LEDGER_PATH", raising=False)
    monkeypatch.setattr(settings, "data_root", tmp_path)
    monkeypatch.setattr(settings, "spend_ledger_path", None)
    assert ledger_path() == tmp_path / "logs" / "spend-ledger.jsonl"
    monkeypatch.setenv("PURSUE_SPEND_LEDGER_PATH", str(tmp_path / "x.jsonl"))
    assert Settings().spend_ledger_path == tmp_path / "x.jsonl"


def test_append_spend_row_shape_and_parent_created(tmp_path: Path) -> None:
    from datetime import UTC, datetime

    path = tmp_path / "a" / "b.jsonl"
    kw: dict[str, Any] = dict(what="w", usd_meter=0.25, cap_usd=2.0, approval=OK_URL,
                              key_source="env", tool="t")
    paid_run.append_spend_row(path, now=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), **kw)
    paid_run.append_spend_row(path, **kw)
    rows = _rows(path)
    assert len(rows) == 2 and list(rows[0]) == LEDGER_KEYS
    assert rows[0]["ts"] == "2026-01-02T03:04:05.000Z"
    assert rows[0]["tranche"] is None and rows[0]["usd_bill_est"] == rows[0]["usd_meter"] == 0.25


def test_embed_success_appends_one_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any], ledger: Path
) -> None:
    from pursue_index.embed import pipeline as embed_pipeline

    class _S(_Summary):
        embedded = 7
        spent_usd = 0.0123

    monkeypatch.setattr(embed_pipeline, "embed_run", lambda **_k: _S())
    monkeypatch.setenv("VOYAGE_API_KEY", SENTINEL)
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "2")
    assert r.exit_code == 0, r.stdout
    rows = _rows(ledger)
    assert len(rows) == 1 and list(rows[0]) == LEDGER_KEYS
    assert rows[0] | {"ts": ""} == {
        "ts": "", "what": "embed run voyage-3: 7 pages", "tranche": None,
        "usd_meter": 0.0123, "usd_bill_est": 0.0123, "cap_usd": 2.0,
        "approval": OK_URL, "key_source": "env", "tool": "embed run",
    }
    assert SENTINEL not in ledger.read_text()


def test_embed_keyring_source_recorded_and_key_never_written(
    tmp_path: Path, embed_fakes: dict[str, Any], ledger: Path
) -> None:
    _keyring({("pursue", "voyage"): SENTINEL})
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "2")
    assert r.exit_code == 0, r.stdout
    assert _rows(ledger)[0]["key_source"] == "keyring"
    assert SENTINEL not in ledger.read_text() and SENTINEL not in r.stdout


def test_embed_cap_reached_still_appends_partial_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any], ledger: Path
) -> None:
    from pursue_index.embed import pipeline as embed_pipeline
    from pursue_index.embed.spend import EmbedCapReachedError

    class _S(_Summary):
        embedded = 3
        spent_usd = 0.9

    def _raise(**_k: Any) -> None:
        raise EmbedCapReachedError("stopped", _S())  # type: ignore[arg-type]

    monkeypatch.setattr(embed_pipeline, "embed_run", _raise)
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "1")
    assert r.exit_code == 2, r.stdout
    rows = _rows(ledger)
    assert len(rows) == 1 and rows[0]["usd_meter"] == 0.9
    assert rows[0]["what"] == "embed run voyage-3: 3 pages"


def test_refused_embed_appends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any], ledger: Path
) -> None:
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    assert _embed(tmp_path, "--cost-cap-usd", "1").exit_code == 2
    assert _embed(tmp_path, "--approval", OK_URL).exit_code == 2
    assert not ledger.exists() and not ledger.parent.exists()


def test_embed_unwritable_ledger_exits_3_and_keeps_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, embed_fakes: dict[str, Any]
) -> None:
    from pursue_index.config import settings

    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a directory")
    monkeypatch.setattr(settings, "spend_ledger_path", blocker / "sub" / "l.jsonl")
    monkeypatch.setenv("VOYAGE_API_KEY", "k")
    r = _embed(tmp_path, "--approval", OK_URL, "--cost-cap-usd", "2")
    assert r.exit_code == 3, r.stdout
    assert embed_fakes["runs"] == 1
    assert "usd_meter" in r.stdout and "blocker" not in r.stdout


def test_transcribe_live_smoke_appends_one_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ledger: Path
) -> None:
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", SENTINEL)
    _, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, [*base, "--live-smoke", "aud1", "--approval", OK_URL,
                            "--cost-cap-usd", "3"])
    assert r.exit_code == 0, r.stdout
    rows = _rows(ledger)
    assert len(rows) == 1 and list(rows[0]) == LEDGER_KEYS
    assert rows[0]["what"] == "transcribe aud1" and rows[0]["tool"] == "transcribe run"
    assert rows[0]["cap_usd"] == 3.0 and rows[0]["approval"] == OK_URL
    assert rows[0]["key_source"] == "env" and rows[0]["usd_meter"] > 0
    assert rows[0]["usd_bill_est"] == rows[0]["usd_meter"]
    assert SENTINEL not in ledger.read_text()


def test_refused_transcribe_appends_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ledger: Path
) -> None:
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "k")
    calls, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, [*base, "--live-smoke", "aud1", "--cost-cap-usd", "1"])
    assert r.exit_code == 2 and calls == []
    assert not ledger.exists()


def test_transcribe_unwritable_ledger_exits_3_and_keeps_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pursue_index.config import settings

    blocker = tmp_path / "blocker"
    blocker.write_text("a file")
    monkeypatch.setattr(settings, "spend_ledger_path", blocker / "sub" / "l.jsonl")
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "k")
    calls, base = _tx_setup(tmp_path, monkeypatch)
    r = runner.invoke(app, [*base, "--live-smoke", "aud1", "--approval", OK_URL,
                            "--cost-cap-usd", "3"])
    assert r.exit_code == 3, r.stdout
    assert calls == ["aud1.mp4"]
    assert any((tmp_path / "ocr").rglob("*aud1*"))
