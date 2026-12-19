"""The release gate runs on a change to any web module its own tests import.

Step 5c runs the web invariant tests, but only on PRs the workflow's ``paths``
filter selects, and the filter names ``web/scripts`` files one by one. A module
split out of a listed file (and imported by it) must be listed too, or an edit
to that module alone would merge without the tests that cover it ever running.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
_IMPORT = re.compile(r"""(?:from|import)\s*\(?\s*["'](\./[^"']+\.mjs)["']""")


def _trigger_paths() -> list[str]:
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "release-gate.yml").read_text())
    on = workflow.get("on") or workflow.get(True)  # PyYAML reads a bare `on:` as True
    return on["pull_request"]["paths"]


def _watched(rel: str, paths: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(rel, p) for p in paths)


def _local_imports(path: Path) -> list[str]:
    return [m.group(1)[2:] for m in _IMPORT.finditer(path.read_text())]


def test_modules_imported_by_watched_web_scripts_are_watched() -> None:
    paths = _trigger_paths()
    scripts = ROOT / "web" / "scripts"
    watched = [p for p in sorted(scripts.glob("*.mjs")) if _watched(f"web/scripts/{p.name}", paths)]
    assert watched, "no web/scripts file is in the release gate's paths filter"
    missing = sorted(
        {f"web/scripts/{name}"
         for src in watched for name in _local_imports(src)
         if (scripts / name).is_file() and not _watched(f"web/scripts/{name}", paths)}
    )
    assert not missing, f"imported by a watched web script but not in release-gate paths: {missing}"
