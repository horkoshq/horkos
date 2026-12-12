import sys
from pathlib import Path

import pytest

from horkos.config import resolve_local_path, resolve_relative_file

WINDOWS = sys.platform == "win32"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path / "home" / "dana"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "code" / "acme"


def test_a_relative_file_is_read_from_the_folder(folder: Path) -> None:
    file = resolve_relative_file("roles/team/lead.md", folder=folder)
    assert file == folder / "roles" / "team" / "lead.md"
    assert file.parts[-3:] == ("roles", "team", "lead.md")


@pytest.mark.parametrize(
    ("value", "parts"), [("~", ()), ("~/code/acme", ("code", "acme")), ("~/", ())]
)
def test_a_tilde_means_the_home_folder(
    home: Path, folder: Path, value: str, parts: tuple[str]
) -> None:
    assert resolve_local_path(value, home=home, folder=folder) == home.joinpath(*parts)


def test_only_a_tilde_on_its_own_means_home(home: Path, folder: Path) -> None:
    assert resolve_local_path("~dana/code", home=home, folder=folder) == folder / "~dana" / "code"


def test_a_relative_path_is_read_from_the_folder(home: Path, folder: Path) -> None:
    assert (
        resolve_local_path("../acme-state", home=home, folder=folder)
        == folder / ".." / "acme-state"
    )


def test_an_absolute_path_is_kept(home: Path, folder: Path, tmp_path: Path) -> None:
    absolute = tmp_path / "srv" / "acme"
    assert resolve_local_path(str(absolute), home=home, folder=folder) == absolute


def test_the_stored_value_is_not_changed(home: Path, folder: Path) -> None:
    value = "~/code/acme"
    resolve_local_path(value, home=home, folder=folder)
    assert value == "~/code/acme"


@pytest.mark.skipif(not WINDOWS, reason="backslashes and drive letters are Windows paths")
def test_windows_paths(home: Path, folder: Path) -> None:
    assert resolve_local_path("~\\code\\acme", home=home, folder=folder) == home / "code" / "acme"
    assert resolve_local_path("D:\\code\\acme", home=home, folder=folder) == Path("D:/code/acme")
    assert resolve_local_path("code\\acme", home=home, folder=folder) == folder / "code" / "acme"


@pytest.mark.skipif(WINDOWS, reason="on Windows a backslash separates folders")
def test_a_backslash_is_part_of_a_name_on_posix(home: Path, folder: Path) -> None:
    assert resolve_local_path("~\\code", home=home, folder=folder) == folder / "~\\code"
