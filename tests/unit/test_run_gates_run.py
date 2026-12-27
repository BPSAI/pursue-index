"""``scripts/run_gates.py`` runs the planned commands and judges them by class.

A failing ``warn`` row prints ``WARN: <id>: <reason>`` (and a ``::warning``
annotation under GitHub Actions) and leaves the exit code 0. A failing
``block`` row exits non-zero and stops the run. A shared command runs once.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("run_gates_under_test",
                                                  ROOT / "scripts" / "run_gates.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


rg = _load()

_ROW = """\
  - id: {id}
    cmd: '{cmd}'
    class: {cls}
{extra}    reason: '{reason}'
    reads: [x]
    surfaces: {{ship-ready: e}}
"""
_BLOCK = "    harm: wrong\n    decision: D-100-E7 row 1\n"


def _registry(tmp_path: Path, *rows: tuple[str, str, str]) -> Path:
    """rows: (id, cmd, class). Reasons are '<id> reason'."""
    body = "".join(_ROW.format(id=i, cmd=c, cls=k, reason=f"{i} reason",
                               extra=_BLOCK if k == "block" else "")
                   for i, c, k in rows)
    path = tmp_path / "checks.yaml"
    path.write_text("version: 1\nchecks:\n" + body, encoding="utf-8")
    return path


def _run(reg: Path, *args: str) -> int:
    return rg.main(["--registry", str(reg), "--surface", "ship-ready", "--class", "all", *args])


def test_a_failing_warn_row_warns_and_exits_zero(tmp_path, capsys, monkeypatch) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    reg = _registry(tmp_path, ("w", "exit 3", "warn"), ("b", "true", "block"))
    assert _run(reg) == 0
    out = capsys.readouterr().out
    assert "WARN: w: w reason" in out
    assert "::warning" not in out


def test_under_actions_a_warn_failure_is_annotated(tmp_path, capsys, monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    reg = _registry(tmp_path, ("w", "exit 3", "warn"))
    assert _run(reg) == 0
    assert "::warning title=w::w reason" in capsys.readouterr().out


def test_a_failing_block_row_exits_nonzero_and_stops(tmp_path, capsys) -> None:
    marker = tmp_path / "ran"
    reg = _registry(tmp_path, ("b", "echo boom; exit 4", "block"),
                    ("later", f"touch {marker}", "block"))
    assert _run(reg) == 1
    out = capsys.readouterr().out
    assert "boom" in out  # the command's own output passes through
    assert "FAIL" in out and "b" in out
    assert not marker.exists()


def test_a_shared_cmd_runs_once_for_its_block_and_warn_rows(tmp_path, capsys) -> None:
    count = tmp_path / "count"
    cmd = f"echo x >> {count}; echo \"WARN: shared notice\""
    reg = _registry(tmp_path, ("s", cmd, "block"), ("s-warn", cmd, "warn"))
    assert _run(reg) == 0
    assert count.read_text().count("x") == 1
    assert "WARN: shared notice" in capsys.readouterr().out


def test_annotation_text_is_escaped() -> None:
    assert rg.escape_data("50%\r\nnext") == "50%25%0D%0Anext"
    assert rg.escape_property("a:b,c%\n") == "a%3Ab%2Cc%25%0A"
    line = rg.annotation("warning", "id:1,x", "why\nnot")
    assert line == "::warning title=id%3A1%2Cx::why%0Anot"


def test_json_records_each_row_and_the_verdict(tmp_path, capsys) -> None:
    reg = _registry(tmp_path, ("w", "exit 3", "warn"), ("b", "echo x", "block"))
    out = tmp_path / "result.json"
    assert _run(reg, "--json", str(out)) == 0
    doc = json.loads(out.read_text())
    assert doc["blocked"] is False and doc["warnings"] == ["w"] and doc["failed"] == []
    assert {r["id"]: r["status"] for r in doc["rows"]} == {"w": "warn", "b": "pass"}


def test_an_unknown_only_id_is_refused_with_exit_2(tmp_path, capsys) -> None:
    reg = _registry(tmp_path, ("b", "true", "block"))
    assert _run(reg, "--only", "nope") == 2
    assert "'nope'" in capsys.readouterr().err


def test_python_and_pytest_resolve_to_the_runners_interpreter(tmp_path, capsys) -> None:
    out = tmp_path / "exe"
    cmd = f"python -c \"import sys; print(sys.executable)\" > {out} && pytest --version"
    reg = _registry(tmp_path, ("b", cmd, "block"))
    assert _run(reg) == 0
    assert out.read_text().strip() == sys.executable


def test_dry_run_prints_commands_and_expands_make_rows(tmp_path, capsys) -> None:
    marker = tmp_path / "ran"
    makefile = tmp_path / "Makefile"
    makefile.write_text(f"t:\n\ttouch {marker}\n")
    reg = _registry(tmp_path, ("m", f"make -f {makefile} t", "block"),
                    ("p", f"touch {marker}", "block"))
    assert _run(reg, "--dry-run") == 0
    out = capsys.readouterr().out
    assert out.count(f"touch {marker}") == 2  # make -n's expansion, then the plain cmd
    assert not marker.exists()


def test_gate_record_tails_are_redacted_before_they_are_written(tmp_path, capsys) -> None:
    canary = "API_KEY=REDACT-ME-$(echo CANARY)"  # the cmd text never holds the literal
    reg = _registry(tmp_path, ("w", f"echo {canary}; echo WARN {canary}; exit 3", "warn"),
                    ("b", f"echo {canary}; exit 4", "block"))
    out = tmp_path / "result.json"
    assert _run(reg, "--json", str(out)) == 1
    text = out.read_text()
    assert "REDACT-ME-CANARY" not in text
    assert "<redacted>" in text
