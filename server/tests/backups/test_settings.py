"""The backups section resolved: the state folder's own backups/ by default, a destination read as
horkos.yaml's paths are, the keys to encrypt to; what a backup reads; and which project it is."""

import re
from pathlib import Path

import pytest

from horkos.backups.manifest import ProjectFacts
from horkos.backups.settings import (
    FOLDER,
    Settings,
    backups_folder,
    project_facts,
    resolve,
    sources,
)
from horkos.config import LoadedConfig
from horkos.state import LEDGER_NAME
from tests.backups.kit import build
from tests.config.loader.files import MINIMAL, load

KEY = "age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn9aqmcac8p"


def with_backups(folder: Path, section: str) -> LoadedConfig:
    folder.mkdir(parents=True, exist_ok=True)
    return load(folder, MINIMAL + "backups:\n" + section)


def test_without_a_config_backups_go_to_the_state_folders_own_backups(tmp_path: Path) -> None:
    assert FOLDER == "backups"
    assert backups_folder(tmp_path) == tmp_path / "backups"
    assert resolve(None, tmp_path) == Settings(tmp_path / "backups", ())


def test_without_a_destination_backups_go_there_too(tmp_path: Path) -> None:
    loaded = load(tmp_path)
    assert resolve(loaded, tmp_path / "state") == Settings(tmp_path / "state" / "backups", ())


@pytest.mark.parametrize(
    ("destination", "expected"),
    [("../elsewhere", "project/../elsewhere"), ("~/backups", "home/backups"), ("/srv/b", "/srv/b")],
)
def test_a_destination_is_read_as_horkos_yamls_paths_are(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, destination: str, expected: str
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    loaded = with_backups(tmp_path / "project", f"  destination: {destination}\n")
    found = resolve(loaded, tmp_path / "state")
    assert found.folder == tmp_path / expected
    assert found.encrypt_to == ()


def test_the_keys_to_encrypt_to_come_from_the_section(tmp_path: Path) -> None:
    loaded = with_backups(tmp_path, f"  encrypt_to:\n    - {KEY}\n")
    assert resolve(loaded, tmp_path / "state") == Settings(tmp_path / "state" / "backups", (KEY,))


def test_a_backup_reads_the_ledger_horkos_yaml_and_each_role_file_it_names(tmp_path: Path) -> None:
    loaded = load(tmp_path)
    state = tmp_path / "state"
    found = sources(loaded, state)
    assert (found.state, found.ledger, found.config_file) == (
        state,
        state / LEDGER_NAME,
        loaded.file,
    )
    assert found.role_files == ("roles/reviewer.md",)
    assert (found.with_config, found.with_logs) == (True, False)
    other = sources(loaded, state, tmp_path / "moved.db", with_config=False, with_logs=True)
    assert (other.ledger, other.with_config, other.with_logs) == (
        tmp_path / "moved.db",
        False,
        True,
    )


def test_without_a_config_a_backup_reads_only_the_state(tmp_path: Path) -> None:
    found = sources(None, tmp_path)
    assert (found.config_file, found.role_files, found.ledger) == (None, (), tmp_path / LEDGER_NAME)


def test_a_standard_state_folder_names_its_project_by_its_project_json(tmp_path: Path) -> None:
    built = build(tmp_path, events=0)
    assert project_facts(None, built.state) == ProjectFacts(
        built.state.name, "Acme", str(built.config)
    )


def test_otherwise_the_project_is_the_configs_or_unknown(tmp_path: Path) -> None:
    assert project_facts(None, tmp_path) == ProjectFacts(None, None, None)
    loaded = load(tmp_path)
    found = project_facts(loaded, tmp_path / "moved-state")
    assert found.id is not None
    assert re.fullmatch(r"acme-[0-9a-f]{6}", found.id)
    assert (found.name, found.config_folder) == ("Acme", str(loaded.folder))
    assert project_facts(loaded, tmp_path / "moved-state") == found  # The same id every time.
