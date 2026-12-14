"""The repos tests read git with the user's own global config, as Horkos does. Each test gets an
empty one and a home folder of its own, on every system, so a developer's url.insteadOf or
safe.directory never changes a result, and every common dir cached by one test is forgotten
before the next."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from horkos.repos import refresh
from tests.repos.kit import Scene, make_scene


@pytest.fixture(autouse=True)
def own_git_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    home = tmp_path_factory.mktemp("git-home")
    empty = home / "gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))  # Path.home() on Windows: no clone is under it.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home))
    refresh()
    yield
    refresh()


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return make_scene(tmp_path / "repos")
