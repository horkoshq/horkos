"""location.py: --ledger, or ledger.db in paths.state, or an error that says what to do."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from tests.config.loader.files import MINIMAL, write

runner = CliRunner()


def test_ledger_given(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ledger", "path", "--ledger", "any where/ledger.db"])
    assert (result.exit_code, result.stdout) == (0, f"{Path('any where', 'ledger.db')}\n")


def test_from_paths_state(ledger: Path) -> None:
    result = runner.invoke(app, ["ledger", "path"])
    assert (result.exit_code, result.stdout) == (0, f"{ledger}\n")


def test_paths_state_from_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    write(tmp_path, MINIMAL.replace("~/code/acme\n", "~/code/acme\n  state: ~/horkos-state/acme\n"))
    result = runner.invoke(app, ["ledger", "path"])
    assert result.stdout == f"{tmp_path / 'home' / 'horkos-state' / 'acme' / 'ledger.db'}\n"


def test_no_config_found() -> None:
    result = runner.invoke(app, ["ledger", "list"])
    assert result.exit_code == 2
    assert result.stderr == (
        "error: No ledger to read: no --ledger was given and no horkos.yaml was found.\n"
        "fix: pass the ledger file with --ledger PATH, or set paths.state in horkos.yaml. This "
        "version of Horkos has no standard state folder for your system yet.\n"
    )


def test_no_paths_state(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL)
    result = runner.invoke(app, ["ledger", "stats"])
    assert result.exit_code == 2
    assert "horkos.yaml doesn't set paths.state" in result.stderr


def test_an_invalid_config(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL.replace("handle: dana", "handle: Dana"))
    result = runner.invoke(app, ["ledger", "list"])
    assert result.exit_code == 3
    assert result.stderr == (
        "error: horkos.yaml has 1 problem, so the ledger's folder isn't known.\n"
        "fix: run horkos config validate to see it, or pass --ledger PATH.\n"
    )


def test_a_named_config_that_isnt_there(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ledger", "list", "--config", "missing.yaml"])
    assert result.exit_code == 3
    assert "run horkos config validate to see it" in result.stderr


def test_a_missing_ledger_file(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ledger", "show", "1", "--ledger", "nowhere.db"])
    assert result.exit_code == 1
    assert result.stderr == (
        "error: There's no ledger at nowhere.db.\n"
        "fix: check --ledger, or paths.state in horkos.yaml. Run horkos ledger path to see "
        "which file Horkos reads.\n"
    )
    assert "Traceback" not in result.output


def test_a_file_that_isnt_a_ledger(tmp_path: Path) -> None:
    (tmp_path / "notes.db").write_bytes(b"Acme notes " * 200)
    result = runner.invoke(app, ["ledger", "stats", "--ledger", "notes.db"])
    assert result.exit_code == 1
    assert result.stderr.startswith("error: notes.db isn't a ledger")
