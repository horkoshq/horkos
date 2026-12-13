"""projects.py: slugs, project.json, finding a folder by its config folder, never by name, and
orphans."""

import json
import os
import stat
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from horkos.state import projects
from horkos.state.lock import open_lock_file, try_lock, unlock
from horkos.state.projects import (
    MAKING,
    PROJECT_FILE,
    PROJECTS,
    Project,
    all_projects,
    attach,
    find_project,
    project_folder,
    read_project,
    slug,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Acme", "acme"),
        ("Acme Platform 2", "acme-platform-2"),
        ("  --Acme__API--  ", "acme-api"),
        ("Proyecto Ñandú", "proyecto-nandu"),
        ("日本語", "project"),
        ("", "project"),
        ("...", "project"),
        ("CON", "con-project"),
        ("nul", "nul-project"),
        ("COM¹", "com1-project"),
        ("Lpt3", "lpt3-project"),
        ("ends with a dot.", "ends-with-a-dot"),
        ("x" * 39 + " y", "x" * 39),
        ("a" * 60, "a" * 40),
    ],
)
def test_slugs(name: str, expected: str) -> None:
    made = slug(name)
    assert made == expected
    assert len(made) <= 40


def _config(tmp_path: Path, name: str = "acme") -> Path:
    folder = tmp_path / "code" / name
    folder.mkdir(parents=True)
    return folder


def test_a_new_project_gets_an_owner_only_folder_with_project_json(tmp_path: Path) -> None:
    root, config = tmp_path / "root", _config(tmp_path)
    folder = project_folder(root, config, "Proyecto Ñ")
    assert folder.parent == root / PROJECTS
    assert folder.name.startswith("proyecto-n-")
    assert len(folder.name) == len("proyecto-n-") + 6
    int(folder.name[-6:], 16)
    data = json.loads((folder / PROJECT_FILE).read_text(encoding="utf-8"))
    assert data["config_folder"] == str(config)
    assert data["name"] == "Proyecto Ñ"
    assert data["created"] == data["attached"]
    assert data["created"].endswith("Z")
    if sys.platform != "win32":
        for each in (root, root / PROJECTS, folder):
            assert stat.S_IMODE(each.stat().st_mode) == 0o700
        assert stat.S_IMODE((folder / PROJECT_FILE).stat().st_mode) == 0o600
    assert project_folder(root, config, "Renamed") == folder  # Found again, by its folder.


def test_two_projects_with_the_same_name_never_share_a_folder(tmp_path: Path) -> None:
    root = tmp_path / "root"
    one = project_folder(root, _config(tmp_path, "one"), "Acme")
    two = project_folder(root, _config(tmp_path, "two"), "Acme")
    assert one != two
    assert one.name.startswith("acme-")
    assert two.name.startswith("acme-")


def test_a_taken_suffix_is_drawn_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "root"
    (root / PROJECTS / "acme-aaaaaa").mkdir(parents=True)
    draws = iter(["aaaaaa", "bbbbbb"])

    def token_hex(size: int) -> str:
        return next(draws)

    monkeypatch.setattr(projects.secrets, "token_hex", token_hex)
    assert project_folder(root, _config(tmp_path), "Acme").name == "acme-bbbbbb"


def test_found_through_a_symlink(tmp_path: Path) -> None:
    root, config = tmp_path / "root", _config(tmp_path)
    link = tmp_path / "link"
    try:
        link.symlink_to(config, target_is_directory=True)
    except OSError:  # pragma: no cover - Windows without Developer Mode
        pytest.skip("creating a symlink needs Developer Mode or an elevated shell on Windows")
    folder = project_folder(root, link, "Acme")
    assert find_project(root, config) == read_project(folder)
    assert project_folder(root, config, "Acme") == folder


def test_found_with_another_case_where_the_file_system_ignores_case(tmp_path: Path) -> None:
    root, config = tmp_path / "root", _config(tmp_path, "Acme")
    other = config.with_name("ACME")
    if not other.exists():
        pytest.skip("this file system is case-sensitive: ACME is another folder")
    folder = project_folder(root, config, "Acme")
    assert project_folder(root, other, "Acme") == folder


def test_a_moved_project_leaves_an_orphan_and_attach_wins_it_back(tmp_path: Path) -> None:
    root, config = tmp_path / "root", _config(tmp_path)
    old = project_folder(root, config, "Acme")
    moved = config.rename(tmp_path / "code" / "acme-moved")
    (orphan,) = all_projects(root)
    assert orphan.orphan
    new = project_folder(root, moved, "Acme")  # Made since the move.
    assert new != old
    project = read_project(old)
    assert project is not None
    attached = attach(project, moved, "Acme 2")
    assert attached.attached >= attached.created
    assert read_project(old) == attached
    assert not attached.orphan
    assert find_project(root, moved) == attached  # Newest attached first.
    assert {each.folder for each in all_projects(root)} == {old, new}  # Nothing deleted.


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        '{"config_folder": "/x"}',
        '{"config_folder": 1, "name": "Acme", "created": "2026-12-12T21:02:03Z", '
        '"attached": "2026-12-12T21:02:03Z"}',
        '{"config_folder": "relative", "name": "Acme", "created": "2026-12-12T21:02:03Z", '
        '"attached": "2026-12-12T21:02:03Z"}',
        '{"config_folder": "ABS", "name": 1, "created": "2026-12-12T21:02:03Z", '
        '"attached": "2026-12-12T21:02:03Z"}',
        '{"config_folder": "ABS", "name": "Acme", "created": "2026-12-12T21:02:03", '
        '"attached": "2026-12-12T21:02:03Z"}',
        '{"config_folder": "ABS", "name": "Acme", "created": "yesterday", "attached": "now"}',
    ],
)
def test_a_malformed_project_json_is_no_project(tmp_path: Path, text: str) -> None:
    absolute = json.dumps(str(tmp_path))[1:-1]
    (tmp_path / PROJECT_FILE).write_text(text.replace("ABS", absolute), encoding="utf-8")
    assert read_project(tmp_path) is None
    assert read_project(tmp_path / "missing") is None


def test_all_projects_skips_what_isnt_a_project_folder(tmp_path: Path) -> None:
    root = tmp_path / "root"
    assert all_projects(root) == []
    (root / PROJECTS / "stray").mkdir(parents=True)
    (root / PROJECTS / "notes.txt").write_text("Acme", encoding="utf-8")
    one = project_folder(root, _config(tmp_path), "Acme")
    assert [each.folder for each in all_projects(root)] == [one]


def test_project_data_round_trips(tmp_path: Path) -> None:
    when = datetime(2026, 12, 12, 21, 2, 3, tzinfo=UTC)
    project = Project(tmp_path, tmp_path / "code", "Acme", when, when)
    projects.write_project(project)
    assert read_project(tmp_path) == project
    assert project.data()["created"] == "2026-12-12T21:02:03Z"


def test_making_waits_for_another_command_then_gives_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A command making a folder holds projects.lock; another waits for it, and after
    MAKING_SECONDS gives up with an OSError (TimeoutError), never making a second folder."""
    root, config = tmp_path / "root", _config(tmp_path)
    (root / PROJECTS).mkdir(parents=True)
    fd = open_lock_file(root / PROJECTS, create=True, name=MAKING)
    assert try_lock(fd)
    monkeypatch.setattr(projects, "MAKING_SECONDS", 0.1)
    try:
        with pytest.raises(OSError, match="Another command is making a folder"):
            project_folder(root, config, "Acme")
        timer = threading.Timer(0.05, lambda: unlock(fd))
        timer.start()
        monkeypatch.setattr(projects, "MAKING_SECONDS", 10.0)
        assert project_folder(root, config, "Acme").parent == root / PROJECTS
        timer.join()
    finally:
        os.close(fd)
