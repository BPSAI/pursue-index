"""The clean pass with several pages in flight.

The sidecar must hold the same rows as if pages ran one at a time, in whatever
order they finished, and the cost cap must hold as tightly: at most one page's
cost past the cap, with every paid page saved.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from pursue_index.clean import client as clean_client
from pursue_index.clean import page_loop, runner
from pursue_index.clean.client import ContentFilteredError, Usage

_MODEL = "claude-haiku-4-5-20251001"
_FULL_PAGE = Usage(input_tokens=900, output_tokens=4096, cache_read_tokens=0,
                   cache_creation_tokens=0)
_CHEAP_PAGE = Usage(input_tokens=900, output_tokens=200, cache_read_tokens=0,
                    cache_creation_tokens=0)


def _text(page: int) -> str:
    return f"page {page} of the scanned report"


def _page_of(raw_text: str) -> int:
    return int(raw_text.split()[1])


def _cost(usage: Usage) -> float:
    return clean_client.estimate_cost_usd(
        input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
        cache_read_tokens=usage.cache_read_tokens,
        cache_creation_tokens=usage.cache_creation_tokens,
    )


class _Model:
    """Fake ``clean_page`` that records its calls and how many overlapped."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, usage: Usage = _CHEAP_PAGE) -> None:
        self.usage = usage
        self.calls: list[int] = []
        self.errors: dict[int, Exception] = {}
        self.live = self.peak = 0
        self._lock = threading.Lock()
        monkeypatch.setattr(runner, "clean_page", self)

    def __call__(self, raw_text: str, model_id: str, meter: object = None) -> tuple[str, Usage]:
        page = _page_of(raw_text)
        with self._lock:
            self.calls.append(page)
            self.live += 1
            self.peak = max(self.peak, self.live)
        time.sleep(0.008 if page % 4 == 1 else 0.002)
        with self._lock:
            self.live -= 1
        if page in self.errors:
            raise self.errors[page]
        return raw_text.upper(), self.usage


def _run(card_dir: Path, *, pages: int = 12, budget: float = 10.0, spent: float = 0.0,
         limit: int = 4, blank: int | None = None) -> runner.CardReport:
    card_dir.mkdir(parents=True, exist_ok=True)
    rows = [{"page": n, "text": " " if n == blank else _text(n)} for n in range(1, pages + 1)]
    (card_dir / "pages.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return runner.run_card(
        card_id="card", pages_path=card_dir / "pages.jsonl",
        sidecar_path=card_dir / "cleaned.jsonl", model_id=_MODEL,
        budget_usd=budget, running_cost_usd=spent, page_concurrency=limit,
    )


def _sidecar(card_dir: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (card_dir / "cleaned.jsonl").read_text().splitlines()]


def test_output_matches_a_serial_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = _Model(monkeypatch)
    model.errors[3] = ContentFilteredError("blocked")
    serial = _run(tmp_path / "serial", limit=1, blank=6)
    assert model.peak == 1
    pooled = _run(tmp_path / "pooled", limit=4, blank=6)
    assert model.peak == 4

    def stable(card_dir: Path) -> list[dict[str, Any]]:
        rows = sorted(_sidecar(card_dir), key=lambda r: r["page"])
        return [{k: v for k, v in r.items() if k != "generated_at"} for r in rows]

    assert stable(tmp_path / "pooled") == stable(tmp_path / "serial")
    assert [r["page"] for r in stable(tmp_path / "pooled")] == list(range(1, 13))
    assert pooled.cost_usd == pytest.approx(serial.cost_usd)
    assert (pooled.pages_cleaned, pooled.pages_skipped) == (10, 2)
    assert pooled.output_tokens == serial.output_tokens


@pytest.mark.parametrize("usage", [_CHEAP_PAGE, _FULL_PAGE])
def test_the_cap_is_passed_by_at_most_one_page(
    usage: Usage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With 16 slots the cap still stops the run where a serial run stops."""
    model = _Model(monkeypatch, usage)
    cap, spent = 0.25, 0.1
    with pytest.raises(runner.BudgetExceededError) as caught:
        _run(tmp_path, pages=400, budget=cap, spent=spent, limit=16)

    paid = len(model.calls) * _cost(usage)
    assert model.peak > 1
    assert cap < spent + paid <= cap + _cost(usage) + 1e-9
    assert caught.value.partial_cost_usd == pytest.approx(paid)
    assert caught.value.card_id == "card"
    assert caught.value.pages_cleaned == len(model.calls)
    assert sorted(r["page"] for r in _sidecar(tmp_path)) == sorted(model.calls)


def test_a_page_never_costs_more_than_its_reservation() -> None:
    """The reservation is what makes the cap hold, so it must be an upper bound."""
    raw = "☃ dense text " * 500
    request = clean_client._build_request(raw, _MODEL)
    sent = len(json.dumps(request["system"])) + len(raw.encode())
    worst = Usage(input_tokens=0, output_tokens=request["max_tokens"],
                  cache_read_tokens=0, cache_creation_tokens=sent)
    assert clean_client.max_page_cost_usd(raw) >= _cost(worst)


def test_a_failed_page_keeps_the_paid_pages_and_a_rerun_fills_the_gap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = _Model(monkeypatch)
    model.errors[5] = RuntimeError("connection lost")
    with pytest.raises(RuntimeError, match="connection lost"):
        _run(tmp_path, pages=100, limit=4)
    assert len(model.calls) < 20, "no new pages start after the failure"
    saved = [r["page"] for r in _sidecar(tmp_path)]
    assert sorted(saved) == sorted(set(model.calls) - {5})

    model.errors.clear()
    model.calls.clear()
    _run(tmp_path, pages=20, limit=4)
    assert not set(model.calls) & set(saved)
    assert {r["page"] for r in _sidecar(tmp_path)} >= set(range(1, 21))


def test_the_command_line_passes_the_limit_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pursue_index.cli import clean_cli
    from pursue_index.config import settings

    monkeypatch.setattr(settings, "data_root", tmp_path)
    (tmp_path / "ocr" / "c1").mkdir(parents=True)
    (tmp_path / "ocr" / "c1" / "pages.jsonl").write_text("")
    seen: list[int] = []

    def fake_run_card(**kwargs: Any) -> runner.CardReport:
        seen.append(kwargs["page_concurrency"])
        return runner.CardReport("c1", 0, 0, 0.0, 0, 0, 0)

    monkeypatch.setattr(clean_cli, "run_card", fake_run_card)
    monkeypatch.setattr(clean_cli, "_resolve_cards", lambda *_: ["c1"])
    monkeypatch.setattr(settings, "page_concurrency", 3)
    manifest = tmp_path / "m.json"
    manifest.write_text("{}")

    from typer.testing import CliRunner

    args = ["run", "--manifest", str(manifest)]
    assert CliRunner().invoke(clean_cli.clean_app, args).exit_code == 0
    assert CliRunner().invoke(
        clean_cli.clean_app, [*args, "--page-concurrency", "7"]
    ).exit_code == 0
    assert seen == [3, 7]


def test_the_cap_wording_counts_requests_that_were_never_answered() -> None:
    doc = " ".join((page_loop.__doc__ or "").split())
    assert "every attempt the retry policy may send included" in doc
    assert "a request that was sent and then lost still counts" in doc
    assert "not counting requests that were billed but never answered" not in doc
