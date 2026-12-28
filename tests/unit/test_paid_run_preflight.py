"""The paid-run gate is importable without the CLI, and ``ingest run --from-diff``
checks it before anything is promoted or paid for."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from pursue_index.ocr import llm as ocr_llm
from tests.support.ingest_corpus import Corpus, staged_corpus
from tests.support.ocr_sdk import install_sdk

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("module", [
    "pursue_index.config.paid_run",
    "pursue_index.transcribe._wire",
    "pursue_index.transcribe.client",
])
def test_a_non_cli_importer_never_loads_the_cli_package(module: str) -> None:
    code = (
        f"import sys, {module}\n"
        "print(sorted(m for m in sys.modules if m.startswith('pursue_index.cli')))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True,
        env={"PYTHONPATH": str(REPO_ROOT / "src"), "PATH": "/usr/bin:/bin"}, check=True,
    )
    assert out.stdout.strip() == "[]", out.stdout + out.stderr


@pytest.fixture
def corpus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Corpus:
    real_ocr_image = ocr_llm.ocr_image
    made = staged_corpus(tmp_path, monkeypatch)
    monkeypatch.setattr(ocr_llm, "ocr_image", real_ocr_image)
    install_sdk(monkeypatch)  # the OCR SDK faked, as in test_ingest_ocr_budget
    return made


def _spies(monkeypatch: pytest.MonkeyPatch) -> tuple[list[object], list[object]]:
    promoted: list[object] = []
    downloads: list[object] = []
    monkeypatch.setattr("pursue_index.cli.ingest_promote.promote_and_report",
                        lambda *paths: promoted.append(paths))
    monkeypatch.setattr("pursue_index.cli.download_ocr_cli.download_run",
                        lambda **kw: downloads.append(kw))
    return promoted, downloads


@pytest.mark.parametrize("approval", [
    None,
    "https://github.com/BPSAI/pursue-index/issues/1",
    "https://github.com/BPSAI/pursue-index/issues/1#issuecomment-1\n",
])
def test_from_diff_refuses_a_bad_approval_before_promotion_or_ocr(
    approval: str | None, corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    promoted, downloads = _spies(monkeypatch)
    result = corpus.run(approval=approval)
    assert result.exit_code == 2, result.output
    assert "--approval" in result.output
    assert (promoted, downloads, corpus.ocr_calls, corpus.embedder.texts) == ([], [], [], [])
    assert not (corpus.root / "worklist.txt").exists()


def test_from_diff_refuses_a_keyring_cap_over_five_before_promotion(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    import keyring

    keyring.set_password("pursue", "voyage", "sentinel-not-a-key")
    promoted, downloads = _spies(monkeypatch)
    result = corpus.run("--cost-cap-usd", "6")
    assert result.exit_code == 2, result.output
    assert "sentinel-not-a-key" not in result.output
    assert (promoted, downloads, corpus.ocr_calls) == ([], [], [])


def test_from_diff_with_a_good_approval_still_runs(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch
) -> None:
    promoted, _ = _spies(monkeypatch)
    result = corpus.run()
    assert result.exit_code == 0, result.output
    assert len(promoted) == 1


def test_a_dry_run_needs_no_approval(corpus: Corpus, monkeypatch: pytest.MonkeyPatch) -> None:
    promoted, downloads = _spies(monkeypatch)
    result = corpus.run("--dry-run", approval=None, ocr_budget_usd=None)
    assert result.exit_code == 0, result.output
    assert (promoted, downloads) == ([], [])
