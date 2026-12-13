"""location.py: --ledger, ledger.db in paths.state, or in the project's standard state folder,
or an error that says what to do."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.state import PathTooLong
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
        "fix: pass the ledger file with --ledger PATH, or run the command in your project's "
        "folder, or name its horkos.yaml with --config.\n" + "code: ledger.missing\n"
    )


def test_no_paths_state_reads_the_standard_folder(tmp_path: Path, state_home: Path) -> None:
    """With no paths.state, the ledger is in the project's standard state folder, made then."""
    write(tmp_path, MINIMAL)
    result = runner.invoke(app, ["ledger", "path"])
    assert result.exit_code == 0, result.stderr
    found = Path(result.stdout.strip())
    assert found.name == "ledger.db"
    assert found.parent.parent == state_home / "projects"
    assert found.parent.name.startswith("acme-")
    stats = runner.invoke(app, ["ledger", "stats"])
    assert (stats.exit_code, stats.stderr.splitlines()[0]) == (
        1,
        f"error: There's no ledger at {found}.",
    )


def test_a_state_folder_that_cant_be_made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path, MINIMAL)
    (tmp_path / "taken").write_text("Acme", encoding="utf-8")
    monkeypatch.setenv("HORKOS_STATE_HOME", str(tmp_path / "taken"))
    result = runner.invoke(app, ["ledger", "path"])
    assert result.exit_code == 1
    assert result.stderr.startswith("error: Can't make the project's state folder: ")
    assert "set paths.state in horkos.yaml" in result.stderr


def test_a_path_too_long_for_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path, MINIMAL)
    too_long = PathTooLong(tmp_path / "deep", 300, 259)

    def refuse(folder: Path, ledger: Path) -> PathTooLong:
        return too_long

    monkeypatch.setattr("horkos.state.location.long_path_problem", refuse)
    result = runner.invoke(app, ["ledger", "path"])
    assert result.exit_code == 3
    assert result.stderr.startswith(f"error: {too_long.what}")


def test_an_invalid_config(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL.replace("handle: dana", "handle: Dana"))
    result = runner.invoke(app, ["ledger", "list"])
    assert result.exit_code == 3
    assert result.stderr == (
        "error: horkos.yaml has 1 problem, so the ledger's folder isn't known.\n"
        "fix: run horkos config validate to see it, or pass --ledger PATH.\n"
        + "code: config.identifier\n"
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
        "fix: check --ledger, or paths.state in horkos.yaml. Run horkos state path to see "
        "which folder Horkos reads, and why.\n" + "code: ledger.missing\n"
    )
    assert "Traceback" not in result.output


def test_a_file_that_isnt_a_ledger(tmp_path: Path) -> None:
    (tmp_path / "notes.db").write_bytes(b"Acme notes " * 200)
    result = runner.invoke(app, ["ledger", "stats", "--ledger", "notes.db"])
    assert result.exit_code == 1
    assert result.stderr.startswith("error: notes.db isn't a ledger")
