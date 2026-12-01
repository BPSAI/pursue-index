"""The built /finds listing check must run in CI, not only in a local `npm test`."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _scripts() -> dict[str, str]:
    return json.loads((ROOT / "web/package.json").read_text())["scripts"]


def _gate_npm_scripts() -> set[str]:
    """npm scripts the release gate runs, following `npm run x && npm run y` chains."""
    text = (ROOT / ".github/workflows/release-gate.yml").read_text()
    return set(re.findall(r"npm run ([\w:-]+)", text))


def _expand(names: set[str], scripts: dict[str, str]) -> str:
    seen, todo, cmds = set(), list(names), []
    while todo:
        name = todo.pop()
        if name in seen or name not in scripts:
            continue
        seen.add(name)
        cmds.append(scripts[name])
        todo.extend(re.findall(r"npm run ([\w:-]+)", scripts[name]))
    return " ".join(cmds)


def test_release_gate_runs_the_built_finds_listing_check() -> None:
    commands = _expand(_gate_npm_scripts(), _scripts())
    assert "scripts/finds-listing-built.test.mjs" in commands
