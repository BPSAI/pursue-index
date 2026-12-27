"""``.wiring-baseline.json`` allowlists only scripts something actually runs.

The wiring guard flags a module nothing imports. A standalone script is
imported by nothing by design, so it is baselined, but only while a workflow,
the Makefile or an operator runbook (docs/runbooks/) runs it: a baselined
script nothing runs is real dead code.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_every_baselined_script_is_run_by_a_workflow_makefile_or_runbook() -> None:
    baseline = json.loads((REPO_ROOT / ".wiring-baseline.json").read_text())
    assert baseline["schema"] == "bpsai-wiring-baseline/v1"
    runners = [p.read_text() for p in (REPO_ROOT / ".github" / "workflows").glob("*.yml")]
    runners.append((REPO_ROOT / "Makefile").read_text())
    runners += [p.read_text() for p in (REPO_ROOT / "docs" / "runbooks").glob("*.md")]
    for entry in baseline["entries"]:
        path = entry["file"]
        assert path.startswith("scripts/") and entry["kind"] == "module", entry
        assert (REPO_ROOT / path).is_file(), path
        assert any(runs(path, text) for text in runners), f"{path} is baselined but nothing runs it"


def runs(path: str, text: str) -> bool:
    """Whether ``text`` (a workflow, the Makefile or a runbook) runs ``path``.

    The forms in use: ``python <path>``, ``$(PYTHON) <path>``, the isolated
    ``python3 -I <path>``, and a workflow that runs the base branch's copy
    (``git show "$BASE_SHA:<path>" > <tmp>`` then ``python3 -I <tmp>``).
    """
    if any(f"{cmd} {path}" in text for cmd in ("python", "$(PYTHON)", "python3 -I", "python3")):
        return True
    return f'git show "$BASE_SHA:{path}" >' in text and "python3 -I" in text


def test_a_script_nothing_runs_is_not_counted_as_run() -> None:
    assert not runs("scripts/x.py", "echo scripts/x.py\nscripts/x.py --help")
    assert not runs("scripts/x.py", "python3 -I scripts/other.py")
    assert not runs("scripts/x.py", 'git show "$BASE_SHA:scripts/x.py" > copy.py')


def test_each_run_form_counts() -> None:
    assert runs("scripts/x.py", "python scripts/x.py --a")
    assert runs("scripts/x.py", "$(PYTHON) scripts/x.py")
    assert runs("scripts/x.py", "python3 -I scripts/x.py --repo r")
    assert runs("scripts/x.py", 'git show "$BASE_SHA:scripts/x.py" > "$c"; python3 -I "$c"')
