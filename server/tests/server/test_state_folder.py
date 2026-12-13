"""state_folder.py: where the server's state folder is, its lock, the network warning, and
server.json gaining where the server listens."""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

from horkos.config import LoadedConfig
from horkos.output import ExitCode
from horkos.server import ServeError
from horkos.server.state_folder import claim_state, locate, recording
from horkos.state import SERVER, PathTooLong, StateLock, read_holder
from horkos.state.holder import HOLDER_NAME
from horkos.state.projects import PROJECTS
from tests.log_kit import Logs
from tests.server.kit import loaded_config


def _stateless(folder: Path) -> LoadedConfig:
    loaded = loaded_config(folder)
    paths = loaded.config.paths.model_copy(update={"state": None})
    return replace(loaded, config=loaded.config.model_copy(update={"paths": paths}))


def test_no_paths_state_and_no_ledger_is_the_standard_folder(
    tmp_path: Path, state_home: Path
) -> None:
    found = locate(_stateless(tmp_path), None, tmp_path)
    assert (found.chosen_by, found.folder.parent) == ("standard", state_home / PROJECTS)


def test_a_path_too_long_stops_the_start(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    too_long = PathTooLong(tmp_path / "state", 300, 259)

    def refuse(folder: Path, ledger: Path) -> PathTooLong:
        return too_long

    monkeypatch.setattr("horkos.state.location.long_path_problem", refuse)
    with pytest.raises(ServeError) as caught:
        locate(loaded_config(tmp_path), None, tmp_path)
    assert (caught.value.what, caught.value.fix) == (too_long.what, too_long.fix)
    assert (caught.value.exit_code, caught.value.code) == (ExitCode.CONFIG, "state.path-too-long")


def test_a_standard_folder_that_cant_be_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "taken").write_text("Acme", encoding="utf-8")
    monkeypatch.setenv("HORKOS_STATE_HOME", str(tmp_path / "taken"))
    with pytest.raises(ServeError) as caught:
        locate(_stateless(tmp_path), None, tmp_path)
    assert caught.value.what.startswith("Can't make the project's state folder: ")
    assert caught.value.exit_code == ExitCode.FAILED


def test_locate_uses_the_ledgers_folder_or_paths_state(tmp_path: Path) -> None:
    loaded = loaded_config(tmp_path)
    assert locate(loaded, None, tmp_path).folder == tmp_path / "state"
    assert locate(loaded, tmp_path / "x" / "acme.db", tmp_path).folder == tmp_path / "x"


def test_the_state_folder_is_made_owner_only_and_locked(tmp_path: Path) -> None:
    folder = tmp_path / "state"
    with claim_state(folder) as lock:
        assert lock.held
        assert lock.holder.purpose == SERVER
        if sys.platform != "win32":
            assert oct(folder.stat().st_mode & 0o777) == "0o700"
    assert not lock.held
    assert not (folder / HOLDER_NAME).exists()


def test_a_held_folder_is_refused_with_exit_4_and_the_holder(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, "ledger migrate") as other:
        with pytest.raises(ServeError) as caught, claim_state(tmp_path):
            pass  # pragma: no cover - never reached
        error = caught.value
        assert (error.exit_code, error.code) == (ExitCode.REFUSED, "state.locked")
        assert error.what == "The command horkos ledger migrate is already using this state folder."
        assert error.detail[0].startswith(f"Process {other.holder.pid} started at ")
        assert error.fix.startswith("wait for it to finish")
        assert error.data == {"holder": other.holder.data()}


def test_an_unreadable_holder_has_no_detail_line(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER):
        (tmp_path / HOLDER_NAME).write_text("", encoding="utf-8")
        with pytest.raises(ServeError) as caught, claim_state(tmp_path):
            pass  # pragma: no cover - never reached
    assert caught.value.detail == ()
    assert caught.value.data == {"holder": None}


def test_a_folder_that_cant_be_made_fails_with_exit_1(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    with pytest.raises(ServeError) as caught, claim_state(blocker / "state"):
        pass  # pragma: no cover - never reached
    assert caught.value.what.startswith(f"Can't lock the state folder {blocker / 'state'}: ")
    assert caught.value.exit_code == ExitCode.FAILED


def test_a_network_folder_is_warned_about_and_still_served(
    tmp_path: Path, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    def on_nfs(folder: Path) -> str:
        return f"{folder} is on nfs4"

    monkeypatch.setattr("horkos.server.state_folder.network_warning", on_nfs)
    with claim_state(tmp_path) as lock:
        assert lock.held
    line = logs.one("server.state_on_network")
    assert (line["level"], line["message"]) == ("warning", f"{tmp_path} is on nfs4")


def test_recording_writes_where_the_server_listens_then_calls_on_ready(tmp_path: Path) -> None:
    called: list[tuple[str, ...]] = []
    with StateLock.acquire(tmp_path, SERVER) as lock:
        recording(lock, called.append)(("http://127.0.0.1:8787",))
        holder = read_holder(tmp_path)
    assert called == [("http://127.0.0.1:8787",)]
    assert holder is not None
    assert holder.listening == ("http://127.0.0.1:8787",)


def test_a_failed_write_of_server_json_is_logged_and_the_server_goes_on(
    tmp_path: Path, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(self: StateLock, **changes: object) -> None:
        raise OSError(28, "No space left on device")

    called: list[tuple[str, ...]] = []
    with StateLock.acquire(tmp_path, SERVER) as lock:
        monkeypatch.setattr(StateLock, "record", full)
        recording(lock, called.append)(("http://127.0.0.1:8787",))
    assert called == [("http://127.0.0.1:8787",)]
    line = logs.one("server.record_failed")
    assert line["level"] == "warning"
    assert str(line["message"]).startswith(f"Can't write server.json in {tmp_path}: ")
    assert line["fields"] == {"error": "No space left on device"}
