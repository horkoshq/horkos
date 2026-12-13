"""locate.py: the state folder a command names, and how it ends when there's none to be had."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.state import PathTooLong
from tests.config.loader.files import MINIMAL, write

runner = CliRunner()


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    write(tmp_path, MINIMAL)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_a_config_with_problems_ends_with_them() -> None:
    result = runner.invoke(app, ["state", "path", "--config", "missing.yaml"])
    assert result.exit_code == 3


def test_a_path_too_long_for_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    too_long = PathTooLong(tmp_path / "deep", 300, 259)

    def refuse(folder: Path, ledger: Path) -> PathTooLong:
        return too_long

    monkeypatch.setattr("horkos.state.location.long_path_problem", refuse)
    result = runner.invoke(app, ["state", "path"])
    assert result.exit_code == 3
    assert (
        result.stderr
        == f"error: {too_long.what}\nfix: {too_long.fix}\n" + "code: state.path-too-long\n"
    )
    document = json.loads(runner.invoke(app, ["state", "path", "--json"]).stdout)
    assert document == {
        "command": "horkos state path", "ok": False, "error": too_long.what, "fix": [too_long.fix],
        "code": "state.path-too-long", "error_id": None,
    }  # fmt: skip


def test_a_root_that_cant_be_made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "taken").write_text("Acme", encoding="utf-8")
    monkeypatch.setenv("HORKOS_STATE_HOME", str(tmp_path / "taken"))
    result = runner.invoke(app, ["state", "path"])
    assert result.exit_code == 1
    assert result.stderr.startswith("error: Can't make the project's state folder: ")
    assert f"fix: check that you can write to {tmp_path / 'taken'}, or set paths.state" in (
        result.stderr
    )


def test_ledger_decides_without_reading_the_config(tmp_path: Path) -> None:
    (tmp_path / "horkos.yaml").write_text("not: [valid", encoding="utf-8")
    result = runner.invoke(app, ["stop", "--ledger", str(tmp_path / "x" / "ledger.db")])
    assert (result.exit_code, result.stdout) == (0, "No server is running for this project.\n")
