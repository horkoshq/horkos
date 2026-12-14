"""location: a folder's common dir, cached per process until refresh(), and same_folder."""

from pathlib import Path

import pytest

from horkos.repos import git as git_module
from horkos.repos import refresh
from horkos.repos.location import common_dir, same_folder
from tests.repos.kit import Scene


def test_common_dirs_are_cached_until_refresh(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Common dirs are read once per path per process; refresh() forgets them."""
    calls: list[tuple[str, ...]] = []
    real = git_module.run_git

    def spy(folder: Path, *args: str, shown: str) -> git_module.GitResult:
        calls.append(args)
        return real(folder, *args, shown=shown)

    monkeypatch.setattr("horkos.repos.location.run_git", spy)
    first = common_dir(scene.clone, "~/x")
    assert first is not None
    assert first.samefile(scene.clone / ".git")
    assert common_dir(scene.clone, "~/x") == first
    assert len(calls) == 1
    refresh()
    common_dir(scene.clone, "~/x")
    assert len(calls) == 2


def test_a_folder_outside_any_repository_has_no_common_dir(tmp_path: Path) -> None:
    """None, and remembered as None."""
    (tmp_path / "plain").mkdir()
    assert common_dir(tmp_path / "plain", "~/plain") is None
    assert common_dir(tmp_path / "plain", "~/plain") is None


def test_same_folder_compares_what_is_on_disk(tmp_path: Path) -> None:
    """Folders on disk compare by identity; missing ones by their normalised text."""
    (tmp_path / "a").mkdir()
    assert same_folder(tmp_path / "a", tmp_path / "x" / ".." / "a")
    assert same_folder(tmp_path / "gone", tmp_path / "gone")
    assert not same_folder(tmp_path / "gone", tmp_path / "a")
