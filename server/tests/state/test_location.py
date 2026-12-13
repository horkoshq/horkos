"""location.py: one rule for every command: the --ledger file's folder, then paths.state, then the
project's standard state folder, found by its config folder; and the long-path check on each."""

from dataclasses import replace
from pathlib import Path

import pytest

from horkos.config import LoadedConfig
from horkos.state import LEDGER_NAME, PathTooLong, StateLocation, state_folder_for
from horkos.state.projects import PROJECTS
from tests.server.kit import loaded_config


def _stateless(folder: Path) -> LoadedConfig:
    """The kit's config with paths.state unset."""
    loaded = loaded_config(folder)
    paths = loaded.config.paths.model_copy(update={"state": None})
    return replace(loaded, config=loaded.config.model_copy(update={"paths": paths}))


def test_the_ledger_given_decides_the_folder(tmp_path: Path) -> None:
    ledger = tmp_path / "elsewhere" / "acme.db"
    found = state_folder_for(loaded_config(tmp_path), ledger, home=tmp_path)
    assert found == StateLocation(tmp_path / "elsewhere", ledger, "--ledger")
    assert state_folder_for(None, Path("acme.db"), home=tmp_path) == StateLocation(
        Path(), Path("acme.db"), "--ledger"
    )


def test_paths_state_is_read_from_the_config_folder(tmp_path: Path) -> None:
    found = state_folder_for(loaded_config(tmp_path), None, home=tmp_path / "home")
    state = tmp_path / "state"
    assert found == StateLocation(state, state / LEDGER_NAME, "paths.state", found.where)
    assert "horkos.yaml:1:" in found.where  # Where paths.state is set, as the user sees it.


def test_paths_state_from_home(tmp_path: Path) -> None:
    loaded = loaded_config(tmp_path)
    paths = loaded.config.paths.model_copy(update={"state": "~/horkos/acme"})
    homed = replace(loaded, config=loaded.config.model_copy(update={"paths": paths}))
    found = state_folder_for(homed, None, home=tmp_path / "home")
    assert found.folder == tmp_path / "home" / "horkos" / "acme"


def test_no_paths_state_is_the_standard_folder_made_once(tmp_path: Path, state_home: Path) -> None:
    """With neither --ledger nor paths.state: the project's folder under the standard root, made
    the first time, found again after."""
    found = state_folder_for(_stateless(tmp_path), None, home=tmp_path)
    assert found.chosen_by == "standard"
    assert found.where == str(state_home)
    assert found.folder.parent == state_home / PROJECTS
    assert found.folder.name.startswith("acme-")
    assert found.ledger == found.folder / LEDGER_NAME
    assert state_folder_for(_stateless(tmp_path), None, home=tmp_path) == found


def test_the_standard_root_comes_from_the_environment_given(tmp_path: Path) -> None:
    env = {"HORKOS_STATE_HOME": str(tmp_path / "portable")}
    found = state_folder_for(_stateless(tmp_path), None, home=tmp_path, environ=env)
    assert found.folder.parent == tmp_path / "portable" / PROJECTS


def test_a_non_ascii_root_with_spaces(tmp_path: Path) -> None:
    root = tmp_path / "Estado del proyecto ñ"
    env = {"HORKOS_STATE_HOME": str(root)}
    found = state_folder_for(_stateless(tmp_path), None, home=tmp_path, environ=env)
    assert found.folder.is_dir()
    assert found.folder.parent == root / PROJECTS


def test_neither_ledger_nor_config_is_a_mistake(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="needs --ledger or a config"):
        state_folder_for(None, None, home=tmp_path)


@pytest.mark.parametrize("standard", [False, True])
def test_a_path_too_long_is_refused_before_anything_is_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, standard: bool
) -> None:
    """With the long-path check faked to refuse: paths.state, and the standard folder before it's
    made."""
    seen: list[Path] = []

    def refuse(folder: Path, ledger: Path) -> PathTooLong:
        seen.append(folder)
        return PathTooLong(folder, 300, 259)

    monkeypatch.setattr("horkos.state.location.long_path_problem", refuse)
    loaded = _stateless(tmp_path) if standard else loaded_config(tmp_path)
    env = {"HORKOS_STATE_HOME": str(tmp_path / "root")}
    with pytest.raises(PathTooLong):
        state_folder_for(loaded, None, home=tmp_path, environ=env)
    assert not (tmp_path / "root").exists()
    assert seen[0].name == ("acme-000000" if standard else "state")
