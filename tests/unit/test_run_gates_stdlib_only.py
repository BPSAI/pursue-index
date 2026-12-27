"""``scripts/run_gates.py`` loads with only the standard library and PyYAML.

``_gate_plan.py`` documents that rule so ``--dry-run`` planning works in a
bare interpreter; ``redact`` therefore lives in a stdlib-only module that
both the gate runner and the autopilot use.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS = REPO_ROOT / "scripts"

_PROBE = """
import importlib.abc, sys
class _Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "pursue_index" or name.startswith("pursue_index."):
            raise ImportError("pursue_index must not be imported: " + name)
sys.meta_path.insert(0, _Block())
sys.path.insert(0, {scripts!r})
import run_gates
assert not [m for m in sys.modules if m.split(".")[0] == "pursue_index"]
assert run_gates.redact("API_KEY=abc123") == "API_KEY=<redacted>"
print("ok")
"""


def test_run_gates_imports_with_no_pursue_index_package() -> None:
    run = subprocess.run(
        [sys.executable, "-I", "-c", _PROBE.format(scripts=str(SCRIPTS))],
        capture_output=True, text=True, check=False, timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "ok"


def test_redact_has_one_home() -> None:
    from pursue_index.tranche_autopilot import _redact, result

    sys.path.insert(0, str(SCRIPTS))
    try:
        import run_gates
    finally:
        sys.path.remove(str(SCRIPTS))
    assert result.redact is _redact.redact
    assert result.__dict__.get("_SECRETS") is None
    assert "_SECRETS" not in Path(run_gates.__file__).read_text(encoding="utf-8")
    sample = "GH_TOKEN=abc and sk-aaaaaaaaaaaaaaaa"
    assert run_gates.redact(sample) == _redact.redact(sample)
