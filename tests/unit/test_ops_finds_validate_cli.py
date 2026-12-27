"""``pursue ops finds-validate`` runs the finds validator with the given paths."""

from __future__ import annotations

from typer.testing import CliRunner

from pursue_index.cli.commands import app
from pursue_index.cli.ops_cli import ops_app

runner = CliRunner()


def test_finds_validate_passes_its_arguments_to_the_validator(monkeypatch) -> None:
    seen: list[list[str]] = []

    def fake_main(argv: list[str] | None = None) -> int:
        seen.append(list(argv or []))
        return 0

    monkeypatch.setattr("pursue_index.finds_validator.main", fake_main)
    result = runner.invoke(ops_app, ["finds-validate", "--strict", "a.mdx", "b.mdx"])
    assert result.exit_code == 0, result.output
    assert seen == [["--strict", "a.mdx", "b.mdx"]]


def test_finds_validate_exits_with_the_validator_code(monkeypatch) -> None:
    monkeypatch.setattr("pursue_index.finds_validator.main", lambda argv=None: 1)
    result = runner.invoke(ops_app, ["finds-validate"])
    assert result.exit_code == 1


def test_finds_validate_is_reachable_from_the_pursue_cli(monkeypatch) -> None:
    monkeypatch.setattr("pursue_index.finds_validator.main", lambda argv=None: 0)
    result = runner.invoke(app, ["ops", "finds-validate"])
    assert result.exit_code == 0, result.output


def test_validator_main_reads_an_explicit_argv(tmp_path, monkeypatch) -> None:
    from pursue_index import finds_validator

    monkeypatch.setattr("sys.argv", ["ignored", "--strict"])
    missing = tmp_path / "nope.mdx"
    try:
        finds_validator.main([str(missing)])
    except FileNotFoundError as exc:
        assert "nope.mdx" in str(exc)
    else:  # pragma: no cover - a missing file must be read, not skipped
        raise AssertionError("main() ignored its argv")
