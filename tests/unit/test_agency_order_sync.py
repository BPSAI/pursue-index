"""AGENCY_ORDER lives in Python (atlas build guard) and TypeScript (legend).

Each side has its own test against its own copy; this one pins the two
copies to each other so a one-sided edit fails here.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TS_FILE = REPO_ROOT / "web" / "src" / "components" / "atlas-helpers.ts"
SCRIPT = REPO_ROOT / "scripts" / "build_atlas_layout.py"


def _load_script():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("build_atlas_layout", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ts_agency_order() -> list[str]:
    src = TS_FILE.read_text(encoding="utf-8")
    block = re.search(r"AGENCY_ORDER\s*=\s*\[(.*?)\]\s*as const", src, re.S)
    assert block, "AGENCY_ORDER literal not found in atlas-helpers.ts"
    return re.findall(r'"([^"]+)"', block.group(1))


def test_python_and_typescript_agency_order_match() -> None:
    assert list(_load_script().AGENCY_ORDER) == _ts_agency_order()


GLOBAL_CSS = REPO_ROOT / "web" / "src" / "styles" / "global.css"
_HEX_CALL_RE = re.compile(r'hexToRgba\("(#[0-9a-fA-F]{6})"\)')
_SIGNAL_TOKEN_RE = re.compile(r"--color-(signal-[a-z\-]+):\s*(#[0-9a-fA-F]{6})\s*;")


def _ts_category_colors() -> list[str]:
    src = TS_FILE.read_text(encoding="utf-8")
    block = re.search(r"function categoryColors\(\).*?\[(.*?)\];", src, re.S)
    assert block, "categoryColors literal not found in atlas-helpers.ts"
    return [h.lower() for h in _HEX_CALL_RE.findall(block.group(1))]


def test_tranche_agencies_have_a_slot() -> None:
    """Agencies the d003 tranche brings in must have an AGENCY_ORDER slot."""
    order = list(_load_script().AGENCY_ORDER)
    for agency in (
        "Federal Aviation Administration",
        "National Archives and Records Administration",
    ):
        assert agency in order, f"{agency!r} has no AGENCY_ORDER slot"


def test_every_agency_color_is_a_distinct_signal_token() -> None:
    """One categoryColors entry per agency (plus UNKNOWN), each agency color
    backed by its own --color-signal-* token in global.css."""
    colors = _ts_category_colors()
    order = list(_load_script().AGENCY_ORDER)
    assert len(colors) == len(order) + 1
    agency_colors = colors[: len(order)]
    assert len(set(agency_colors)) == len(agency_colors), "duplicate agency color"
    css = GLOBAL_CSS.read_text(encoding="utf-8")
    tokens = {hex_.lower() for _, hex_ in _SIGNAL_TOKEN_RE.findall(css)}
    missing = [c for c in agency_colors if c not in tokens]
    assert not missing, f"agency colors with no --color-signal-* token: {missing}"
