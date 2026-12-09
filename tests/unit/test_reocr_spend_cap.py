"""``--max-spend-usd`` on the re-OCR scripts caps spend, and 0 sends nothing.

Each script runs through ``main`` on one two-page PDF. Only the provider clients,
the rasterizer and the R2 client are stand-ins, so a recorded call is one that
would have been paid for.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from pursue_index.ocr import llm as ocr_llm
from pursue_index.ocr import llm_cache

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import reocr_altered  # noqa: E402
import reocr_content_filter_retry  # noqa: E402
import reocr_pre_edit_altered  # noqa: E402

SHA = "a" * 64
PAGES = [Image.new("RGB", (8, 8), color) for color in ("white", "black")]
REPLY = json.dumps({"text": "paid", "confidence": 90})

Run = Callable[[str], int]


class _Provider:
    """Both providers' clients in one; records each request it is sent."""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.messages = SimpleNamespace(create=self._anthropic)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._openai))

    def _anthropic(self, **request) -> SimpleNamespace:
        self.sent.append(request)
        return SimpleNamespace(
            content=[SimpleNamespace(text=REPLY)],
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
        )

    def _openai(self, **request) -> SimpleNamespace:
        self.sent.append(request)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=REPLY))],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=100),
        )


@pytest.fixture
def provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Provider:
    fake = _Provider()
    r2 = SimpleNamespace(
        get_object=lambda **_kw: {"Body": SimpleNamespace(read=lambda: b"%PDF")}
    )
    monkeypatch.setattr(ocr_llm, "_get_anthropic_client", lambda: fake)
    monkeypatch.setattr(ocr_llm, "_cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(ocr_llm.settings, "ocr_llm_provider", "anthropic")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    for name, stub in {
        "openai": SimpleNamespace(OpenAI=lambda **_kw: fake),
        "pdf2image": SimpleNamespace(convert_from_bytes=lambda _pdf, dpi: PAGES),
        "r2_archive_assets": SimpleNamespace(make_r2_client=lambda: r2),
    }.items():
        monkeypatch.setitem(sys.modules, name, stub)
    return fake


def _runner(script, tmp_path: Path, *args: str) -> Run:
    """Run ``script`` with a given cap and return its exit code."""

    def run(cap: str) -> int:
        try:
            # ``=`` so argparse takes ``-inf`` as a value, not as an option.
            return script.main(
                ["--out-dir", str(tmp_path / "out"), *args, f"--max-spend-usd={cap}"]
            )
        except SystemExit as stop:
            return stop.code

    return run


def _history(tmp_path: Path) -> str:
    path = tmp_path / "byte-history.json"
    entry = {"byte_sha256": SHA, "archive_key": f"archive/{SHA}.pdf"}
    path.write_text(json.dumps({"card": [entry, entry]}))
    return str(path)


def _archive(tmp_path: Path) -> str:
    folder = tmp_path / "archive"
    folder.mkdir()
    (folder / f"{SHA}.pdf").write_bytes(b"%PDF")
    return str(folder)


def _altered(tmp_path: Path, _monkeypatch) -> Run:
    return _runner(reocr_altered, tmp_path, "--byte-history", _history(tmp_path))


def _pre_edit(tmp_path: Path, _monkeypatch) -> Run:
    return _runner(
        reocr_pre_edit_altered, tmp_path,
        "--byte-history", _history(tmp_path), "--r2-mirror", _archive(tmp_path),
    )


def _content_filter(tmp_path: Path, monkeypatch) -> Run:
    target = {
        "card_id": "card", "resume_from": 1, "byte_sha256": SHA,
        "archive_key": f"archive/{SHA}.pdf", "target_dir": "unused",
    }
    monkeypatch.setattr(reocr_content_filter_retry, "_DEFAULT_TARGETS_POST", [target])
    return _runner(
        reocr_content_filter_retry, tmp_path, "--nas-archive", _archive(tmp_path)
    )


CACHED = {
    "reocr_altered.py": _altered,
    "reocr_pre_edit_altered.py": _pre_edit,
}
SCRIPTS = {**CACHED, "reocr_content_filter_retry.py": _content_filter}


def _written(tmp_path: Path) -> list[str]:
    path = tmp_path / "out" / "card" / "pages.jsonl"
    if not path.exists():
        return []
    return [json.loads(line)["text"] for line in path.read_text().splitlines()]


@pytest.mark.parametrize("script", SCRIPTS)
@pytest.mark.parametrize("cap", ["inf", "-inf", "nan", "-1"])
def test_an_unusable_cap_is_refused_before_any_paid_call(
    script: str, cap: str, provider: _Provider, tmp_path: Path, monkeypatch, capsys
) -> None:
    code = SCRIPTS[script](tmp_path, monkeypatch)(cap)
    assert provider.sent == []
    assert code == 2
    assert "argument --max-spend-usd: " in capsys.readouterr().err


@pytest.mark.parametrize("script", SCRIPTS)
def test_a_cap_of_zero_is_accepted_and_sends_nothing(
    script: str, provider: _Provider, tmp_path: Path, monkeypatch, capsys
) -> None:
    code = SCRIPTS[script](tmp_path, monkeypatch)("0")
    assert provider.sent == []
    assert code != 2
    assert _written(tmp_path) == []
    out, err = capsys.readouterr()
    assert "cap $0.00" in out + err  # the run says why it stopped


@pytest.mark.parametrize("script", CACHED)
def test_a_cap_of_zero_still_writes_cached_pages(
    script: str, provider: _Provider, tmp_path: Path, monkeypatch
) -> None:
    for page in PAGES:
        llm_cache.store(tmp_path / "cache", ocr_llm._cache_key(page), "cached", 90.0)
    assert CACHED[script](tmp_path, monkeypatch)("0") == 0
    assert provider.sent == []
    assert _written(tmp_path) == ["cached", "cached"]


@pytest.mark.parametrize("script", SCRIPTS)
def test_a_positive_cap_pays_for_the_pages(
    script: str, provider: _Provider, tmp_path: Path, monkeypatch
) -> None:
    assert SCRIPTS[script](tmp_path, monkeypatch)("5") == 0
    assert len(provider.sent) == len(PAGES)
    assert _written(tmp_path) == ["paid", "paid"]
