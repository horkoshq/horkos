"""attach.py: horkos state attach, for a project that moved: asks, rewrites project.json under the
folder's lock, and refuses while a server runs or for a folder that isn't a state folder."""

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.state import SERVER, StateLock
from horkos.state.projects import PROJECTS, find_project, project_folder, read_project
from tests.config.loader.files import MINIMAL, write

runner = CliRunner()


@pytest.fixture
def moved(tmp_path: Path, state_home: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """A project whose folder was made at code/acme, then moved to code/acme-moved: its old state
    folder, and the folder it's in now, the current folder."""
    old = tmp_path / "code" / "acme"
    old.mkdir(parents=True)
    write(old, MINIMAL)
    folder = project_folder(state_home, old, "Acme")
    new = old.rename(tmp_path / "code" / "acme-moved")
    monkeypatch.chdir(new)
    monkeypatch.setenv("COLUMNS", "200")
    return folder, new


def test_attach_with_yes_points_the_folder_here(moved: tuple[Path, Path], state_home: Path) -> None:
    folder, new = moved
    made_since = runner.invoke(app, ["state", "path", "--json"])  # Makes a new, empty folder.
    since = Path(json.loads(made_since.stdout)["folder"])
    result = runner.invoke(app, ["state", "attach", str(folder), "--yes"])
    assert result.exit_code == 0, result.stderr
    assert result.stdout.splitlines()[:3] == [
        "Project   Acme",
        f"Was for   {new.with_name('acme')} (gone)",
        f"Now for   {new}",
    ]
    assert (
        f"Attached {folder} to this project. The folder it used until now, {since}" in result.stdout
    )
    project = read_project(folder)
    assert project is not None
    assert project.config_folder == new
    assert find_project(state_home, new) == project
    assert since.is_dir()  # Kept, never deleted.
    again = runner.invoke(app, ["state", "path", "--json"])
    assert json.loads(again.stdout)["folder"] == str(folder)


def test_attach_by_name_with_json(moved: tuple[Path, Path]) -> None:
    folder, new = moved
    result = runner.invoke(app, ["state", "attach", folder.name, "--yes", "--json"])
    document = json.loads(result.stdout)
    assert document == {
        "command": "horkos state attach", "folder": str(folder), "config_folder": str(new),
        "ok": True, "applied": True, "previous": None,
    }  # fmt: skip


def test_attach_asks_and_a_no_changes_nothing(
    moved: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, new = moved

    def is_tty(stream: object) -> bool:
        return True

    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", is_tty)
    result = runner.invoke(app, ["state", "attach", str(folder)], input="n\n")
    assert result.exit_code == 1
    assert f"Point {folder} at this project? [y/N]" in result.stdout
    assert "Nothing changed." in result.stdout
    project = read_project(folder)
    assert project is not None
    assert project.config_folder != new


def test_json_without_yes_is_refused(moved: tuple[Path, Path]) -> None:
    result = runner.invoke(app, ["state", "attach", str(moved[0]), "--json"])
    assert result.exit_code == 2
    assert json.loads(result.stdout)["fix"] == ["pass --yes to apply the changes."]


def test_refused_while_a_server_runs_on_the_folder(moved: tuple[Path, Path]) -> None:
    folder, new = moved
    with StateLock.acquire(folder, SERVER) as lock:
        result = runner.invoke(app, ["state", "attach", str(folder), "--yes", "--json"])
    document = json.loads(result.stdout)
    assert result.exit_code == 4
    assert document["error"] == "Another Horkos server is already using this state folder."
    assert document["holder"]["pid"] == lock.holder.pid
    project = read_project(folder)
    assert project is not None
    assert project.config_folder != new
    with StateLock.acquire(folder, "ledger migrate"):
        words = runner.invoke(app, ["state", "attach", str(folder), "--yes"])
    assert words.exit_code == 4
    assert "Process " in words.stderr


def test_refused_while_a_server_runs_on_this_projects_folder(
    moved: tuple[Path, Path], state_home: Path
) -> None:
    folder, new = moved
    current = project_folder(state_home, new, "Acme")
    with StateLock.acquire(current, SERVER):
        result = runner.invoke(app, ["state", "attach", str(folder), "--yes"])
    assert result.exit_code == 4
    assert result.stderr == (
        f"error: A server is running for this project, on {current}.\n"
        "fix: stop it with horkos stop, then attach.\n" + "code: state.locked\n"
    )


def test_a_folder_already_attached_is_left_alone(moved: tuple[Path, Path]) -> None:
    folder, _ = moved
    runner.invoke(app, ["state", "attach", str(folder), "--yes"])
    result = runner.invoke(app, ["state", "attach", str(folder), "--yes"])
    assert (result.exit_code, result.stdout) == (0, f"{folder} is already this project's.\n")


def test_not_a_state_folder(moved: tuple[Path, Path], tmp_path: Path, state_home: Path) -> None:
    result = runner.invoke(app, ["state", "attach", str(tmp_path), "--yes"])
    assert result.exit_code == 2
    assert result.stderr.startswith(f"error: {tmp_path} isn't a Horkos state folder")
    elsewhere = tmp_path / "copy"
    elsewhere.mkdir()
    (elsewhere / "project.json").write_bytes((moved[0] / "project.json").read_bytes())
    outside = runner.invoke(app, ["state", "attach", str(elsewhere), "--yes", "--json"])
    assert outside.exit_code == 2
    error = json.loads(outside.stdout)["error"]
    assert error == f"{elsewhere} isn't under the standard state root, {state_home}."
    assert (state_home / PROJECTS).is_dir()


def test_a_project_json_that_cant_be_written(
    moved: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("horkos.state.attach.attach", fail)
    result = runner.invoke(app, ["state", "attach", str(moved[0]), "--yes"])
    assert result.exit_code == 1
    assert result.stderr.startswith(f"error: Can't rewrite {moved[0] / 'project.json'}: Permission")
