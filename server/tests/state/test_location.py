"""location.py: one rule for every command: the --ledger file's folder, or paths.state."""

from dataclasses import replace
from pathlib import Path

import pytest

from horkos.state import LEDGER_NAME, NoStateFolder, StateLocation, state_folder_for
from tests.server.kit import loaded_config


def test_the_ledger_given_decides_the_folder(tmp_path: Path) -> None:
    ledger = tmp_path / "elsewhere" / "acme.db"
    found = state_folder_for(loaded_config(tmp_path), ledger, home=tmp_path)
    assert found == StateLocation(tmp_path / "elsewhere", ledger)
    assert state_folder_for(None, Path("acme.db"), home=tmp_path) == StateLocation(
        Path(), Path("acme.db")
    )


def test_paths_state_is_read_from_the_config_folder(tmp_path: Path) -> None:
    found = state_folder_for(loaded_config(tmp_path), None, home=tmp_path / "home")
    assert found == StateLocation(tmp_path / "state", tmp_path / "state" / LEDGER_NAME)


def test_paths_state_from_home(tmp_path: Path) -> None:
    loaded = loaded_config(tmp_path)
    paths = loaded.config.paths.model_copy(update={"state": "~/horkos/acme"})
    homed = replace(loaded, config=loaded.config.model_copy(update={"paths": paths}))
    found = state_folder_for(homed, None, home=tmp_path / "home")
    assert found.folder == tmp_path / "home" / "horkos" / "acme"


def test_no_ledger_and_no_paths_state_is_no_state_folder(tmp_path: Path) -> None:
    loaded = loaded_config(tmp_path)
    paths = loaded.config.paths.model_copy(update={"state": None})
    stateless = replace(loaded, config=loaded.config.model_copy(update={"paths": paths}))
    with pytest.raises(NoStateFolder):
        state_folder_for(stateless, None, home=tmp_path)
    with pytest.raises(NoStateFolder):
        state_folder_for(None, None, home=tmp_path)
