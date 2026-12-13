"""commands.py: horkos state path and list, in words and with --json."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.ledger import LedgerStore
from horkos.state import SERVER, StateLock
from horkos.state.projects import PROJECTS, project_folder
from tests.config.loader.files import MINIMAL, write

runner = CliRunner()


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project with no paths.state, run from its own folder."""
    folder = tmp_path / "code" / "acme"
    folder.mkdir(parents=True)
    write(folder, MINIMAL)
    monkeypatch.chdir(folder)
    monkeypatch.setenv("COLUMNS", "200")
    return folder


def test_path_of_the_standard_folder(state_home: Path) -> None:
    result = runner.invoke(app, ["state", "path"])
    assert result.exit_code == 0, result.stderr
    folder, chosen = result.stdout.splitlines()
    assert Path(folder).parent == state_home / PROJECTS
    assert chosen == f"Chosen by   the standard state folder for this project, under {state_home}"


def test_path_with_json(state_home: Path) -> None:
    document = json.loads(runner.invoke(app, ["state", "path", "--json"]).stdout)
    folder = Path(document["folder"])
    assert document == {
        "command": "horkos state path", "ok": True, "folder": str(folder),
        "ledger": str(folder / "ledger.db"), "chosen_by": "standard", "where": str(state_home),
    }  # fmt: skip


def test_path_set_by_paths_state(project: Path) -> None:
    write(project, MINIMAL.replace("~/code/acme\n", "~/code/acme\n  state: état\n"))
    result = runner.invoke(app, ["state", "path"])
    assert result.stdout.splitlines() == [
        str(project / "état"),
        "Chosen by   paths.state, set at horkos.yaml:9:3",
    ]


def test_path_with_no_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["state", "path", "--json"])
    assert result.exit_code == 3
    assert json.loads(result.stdout)["ok"] is False


def test_list_with_nothing_yet(state_home: Path) -> None:
    result = runner.invoke(app, ["state", "list"])
    assert (result.exit_code, result.stdout) == (0, f"0 project folders under {state_home}.\n")


def _ledger(folder: Path) -> None:
    with LedgerStore.create(folder / "ledger.db"):
        pass
    os.utime(folder / "ledger.db", (1_765_000_000, 1_765_000_000))


def test_list_shows_running_orphans_and_the_rest(tmp_path: Path, state_home: Path) -> None:
    """Three folders: one with a server on it, one whose project is gone, one never used."""
    running = project_folder(state_home, tmp_path / "code" / "acme", "Acme")
    _ledger(running)
    (tmp_path / "gone").mkdir()
    orphan = project_folder(state_home, tmp_path / "gone", "Café")
    (tmp_path / "gone").rmdir()
    (tmp_path / "unused").mkdir()
    unused = project_folder(state_home, tmp_path / "unused", "Unused")
    with StateLock.acquire(running, SERVER):
        text = runner.invoke(app, ["state", "list", "--ascii"]).stdout.splitlines()
        document = json.loads(runner.invoke(app, ["state", "list", "--json"]).stdout)
    by_folder = {Path(each["folder"]): each for each in document["projects"]}
    assert (by_folder[running]["running"], by_folder[running]["orphan"]) == (True, False)
    assert (by_folder[orphan]["running"], by_folder[orphan]["orphan"]) == (False, True)
    assert by_folder[unused]["last_used"] is None
    assert by_folder[running]["last_used"].startswith("2025-12-0")
    assert by_folder[running]["size"] > 0
    assert by_folder[orphan]["name"] == "Café"
    assert document["root"] == str(state_home)
    assert text[-1] == f"3 project folders under {state_home}."
    lines = {line.split()[1]: line for line in text[:3]}
    assert "running" in lines[running.name]
    assert str(tmp_path / "code" / "acme") in lines[running.name]
    assert "orphan" in lines[orphan.name]
    assert "never used" in lines[unused.name]
    assert lines[unused.name].split()[-2:] == ["-", str(tmp_path / "unused")]


def test_state_shows_its_commands() -> None:
    result = runner.invoke(app, ["state"])
    for name in ("path", "list", "attach"):
        assert name in result.output


def test_path_with_a_ledger_given(tmp_path: Path) -> None:
    result = runner.invoke(app, ["state", "path", "--ledger", str(tmp_path / "x" / "acme.db")])
    assert result.stdout.splitlines() == [
        str(tmp_path / "x"),
        "Chosen by   --ledger, the folder of the ledger file given",
    ]
