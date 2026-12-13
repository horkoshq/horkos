"""standard.py: the standard state root on each system, from faked environments, and owner-only
folders. The root's place for every system is checked on every system."""

import stat
import sys
from pathlib import Path

import pytest

from horkos.state.standard import STATE_HOME, known_local_app_data, make_private, standard_root

HOME = Path("/home/dana")


def _none() -> str | None:
    return None


def test_horkos_state_home_wins_everywhere(tmp_path: Path) -> None:
    for platform in ("linux", "darwin", "win32"):
        env = {STATE_HOME: str(tmp_path), "XDG_STATE_HOME": "/x", "LOCALAPPDATA": "C:\\x"}
        assert standard_root(env, home=HOME, platform=platform, known_folder=_none) == tmp_path


def test_a_relative_horkos_state_home_is_read_from_the_current_folder() -> None:
    assert standard_root({STATE_HOME: "state"}, home=HOME) == Path("state").absolute()


def test_linux_uses_xdg_state_home_or_its_default() -> None:
    assert standard_root({"XDG_STATE_HOME": "/srv/state"}, home=HOME, platform="linux") == Path(
        "/srv/state", "horkos"
    )
    for unset in ({}, {"XDG_STATE_HOME": ""}, {"XDG_STATE_HOME": "relative/state"}):
        found = standard_root(unset, home=HOME, platform="linux")
        assert found == HOME / ".local" / "state" / "horkos", unset


def test_macos_uses_application_support() -> None:
    found = standard_root({"XDG_STATE_HOME": "/srv/state"}, home=HOME, platform="darwin")
    assert found == HOME / "Library" / "Application Support" / "Horkos"


def test_windows_asks_the_known_folder_first() -> None:
    env = {"LOCALAPPDATA": "D:\\Elsewhere"}
    found = standard_root(env, home=HOME, platform="win32", known_folder=lambda: "C:\\Local")
    assert found == Path("C:\\Local") / "Horkos" / "State"


def test_windows_falls_back_to_localappdata_then_the_home_folder() -> None:
    env = {"LOCALAPPDATA": "D:\\Elsewhere"}
    found = standard_root(env, home=HOME, platform="win32", known_folder=_none)
    assert found == Path("D:\\Elsewhere") / "Horkos" / "State"
    for wrong in ({}, {"LOCALAPPDATA": ""}, {"LOCALAPPDATA": "relative"}):
        found = standard_root(wrong, home=HOME, platform="win32", known_folder=_none)
        assert found == HOME / "AppData" / "Local" / "Horkos" / "State", wrong


def test_the_known_folder_exists_only_on_windows() -> None:
    found = known_local_app_data()
    if sys.platform != "win32":
        assert found is None
    else:
        assert found is not None
        assert Path(found).is_dir()
        assert Path(found).name.lower() == "local"


def test_the_real_root_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(STATE_HOME)
    found = standard_root()
    assert found.name in ("horkos", "Horkos", "State")
    assert found.is_absolute()


def test_make_private_makes_every_missing_folder_owner_only(tmp_path: Path) -> None:
    (tmp_path / "kept").mkdir(mode=0o755)
    (tmp_path / "kept").chmod(0o755)
    folder = make_private(tmp_path / "kept" / "state" / "horkos")
    assert folder.is_dir()
    assert make_private(folder) == folder
    if sys.platform != "win32":
        assert stat.S_IMODE((tmp_path / "kept").stat().st_mode) == 0o755
        for each in (tmp_path / "kept" / "state", folder):
            assert stat.S_IMODE(each.stat().st_mode) == 0o700
