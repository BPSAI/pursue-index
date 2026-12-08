"""Haiku 4.5 prices live in one place, and every Haiku cost follows it."""

from __future__ import annotations

import ast
import dataclasses
import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

from pursue_index.clean import client as clean_client
from pursue_index.release import rates

_SRC = Path(__file__).resolve().parents[2] / "src" / "pursue_index"
_M = 1_000_000


def _published() -> dict[str, float]:
    from pursue_index import model_rates

    return dataclasses.asdict(model_rates.HAIKU_4_5)


def test_the_published_figures() -> None:
    assert _published() == {
        "input": 1.00, "output": 5.00,
        "cache_write_5m": 1.25, "cache_write_1h": 2.00, "cache_read": 0.10,
    }


def test_the_constant_cannot_be_changed_in_place() -> None:
    from pursue_index import model_rates

    with pytest.raises(dataclasses.FrozenInstanceError):
        model_rates.HAIKU_4_5.input = 0.0  # type: ignore[misc]


def _clean_costs() -> list[float]:
    kinds = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_creation_tokens")
    return [
        clean_client.estimate_cost_usd(**{k: _M if k == kind else 0 for k in kinds})
        for kind in kinds
    ]


def test_clean_costs_are_the_published_prices() -> None:
    assert _clean_costs() == pytest.approx([1.00, 5.00, 0.10, 1.25])


def _fresh_rates_module(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """A second copy of ``rates``; its table is computed when it is imported."""
    spec = importlib.util.spec_from_file_location("rates_copy", rates.__file__)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "rates_copy", module)
    spec.loader.exec_module(module)
    return module


def test_the_clean_cost_and_the_clean_band_follow_the_constant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pursue_index import model_rates

    costs = _clean_costs()
    band = rates.cost_band(100).stages["clean"].high
    other = {s: r for s, r in rates.RATES_TABLE.items() if s != "clean"}

    doubled = {name: 2 * usd for name, usd in _published().items()}
    monkeypatch.setattr(model_rates, "HAIKU_4_5", model_rates.ModelRates(**doubled))
    copy = _fresh_rates_module(monkeypatch)

    assert _clean_costs() == pytest.approx([2 * c for c in costs])
    assert copy.cost_band(100).stages["clean"].high == pytest.approx(2 * band)
    for stage, rate in other.items():
        assert copy.RATES_TABLE[stage].high == rate.high


# --- no second copy of a price --------------------------------------------
_PRICES = {1.00, 5.00, 1.25, 2.00, 0.10, 0.80, 4.00, 0.08}
# Sonnet's cache-write premium has the same value as a Haiku price.
_NOT_HAIKU = {"CACHE_WRITE_MULTIPLE", "_SONNET_CACHE_WRITE _SONNET_OUT"}


def _literals(node: ast.AST) -> list[float]:
    return [
        n.value for n in ast.walk(node)
        if isinstance(n, ast.Constant)
        and isinstance(n.value, int | float) and not isinstance(n.value, bool)
    ]


def _hard_coded(source: str) -> list[str]:
    """Names given a literal Haiku price.

    Any number assigned to a name containing "haiku" counts. In a module that
    mentions Haiku or cleans pages with it, so does a float equal to a current
    or former Haiku price, and any number given to a name containing "rate".
    """
    about_haiku = "haiku" in source.lower()
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assign):
            names = [n.id for t in node.targets for n in ast.walk(t) if isinstance(n, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            names = [n.id for n in ast.walk(node.target) if isinstance(n, ast.Name)]
        elif isinstance(node, ast.keyword):
            names = [node.arg or ""]
        else:
            continue
        name, numbers = " ".join(names), _literals(node.value)  # type: ignore[arg-type]
        if name in _NOT_HAIKU or not numbers:
            continue
        priced = any(isinstance(n, float) and n in _PRICES for n in numbers)
        rate_name = re.search(r"(^|_)rate(_|$)", name, re.IGNORECASE)
        if "haiku" in name.lower() or (about_haiku and (priced or rate_name)):
            found.append(name)
    return found


def test_no_other_module_hard_codes_a_haiku_price() -> None:
    offenders = {}
    for path in _SRC.rglob("*.py"):
        if path.name == "model_rates.py":
            continue
        source = path.read_text(encoding="utf-8")
        # The clean client prices Haiku calls whether or not it names the model.
        if path == _SRC / "clean" / "client.py":
            source += "\n# haiku"
        if names := _hard_coded(source):
            offenders[str(path.relative_to(_SRC))] = names
    assert offenders == {}


@pytest.mark.parametrize("line", [
    "_HAIKU_OUT = 5",
    "_HAIKU_CACHE_WRITE, _HAIKU_OUT = 1.25 * 0.80, 4.00",
    "# Haiku\n_OUT_PER_M = 5.00",
    "# Haiku\n_RATE_INPUT_PER_M = 1",
    "# Haiku\nprice(output=5.0)",
])
def test_the_scan_finds_a_hard_coded_price(line: str) -> None:
    assert _hard_coded(line)
