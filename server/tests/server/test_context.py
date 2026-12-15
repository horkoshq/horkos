"""context.py: opening the ledger for the server, the request facts, and the WebSocket registry.
Where the ledger is, and the state folder's lock, are in test_state_folder.py."""

import asyncio
import sqlite3
from pathlib import Path

import pytest
from aiohttp import WSMsgType

from horkos.json_data import JsonData
from horkos.ledger import LedgerStore, NewEvent
from horkos.output import ExitCode
from horkos.server import ServeError
from horkos.server.context import WEBSOCKETS, RequestFacts, open_context
from tests.ledger.migrations.fakes import make_v1_ledger, use_fake_versions
from tests.log_kit import Logs
from tests.server.kit import client_for, loaded_config, make_app


def test_an_older_ledger_is_migrated_and_the_backup_logged(
    tmp_path: Path, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_fake_versions(monkeypatch)
    ledger = make_v1_ledger(tmp_path / "ledger.db", 3)
    context = open_context(loaded_config(tmp_path), ledger)
    context.ledger.close()
    line = logs.one("ledger.migrated")
    assert str(line["message"]).startswith("Migrated the ledger from version 1 to ")
    fields = line["fields"]
    assert (fields["from_version"], fields["to_version"]) == (1, 3)  # pyright: ignore[reportIndexIssue]
    assert fields["backup"] == str(tmp_path / "ledger.db.v1.bak")  # pyright: ignore[reportIndexIssue]
    assert (tmp_path / "ledger.db.v1.bak").is_file()


def test_a_newer_ledger_stops_the_server_with_the_fix(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.db"
    open_context(loaded_config(tmp_path), ledger).ledger.close()
    with sqlite3.connect(ledger) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), ledger)
    assert "from a newer Horkos" in caught.value.what
    assert caught.value.fix.startswith("update Horkos")
    assert caught.value.exit_code == ExitCode.FAILED


def test_a_ledger_that_cant_be_made_is_refused(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), blocker / "ledger.db")
    assert caught.value.exit_code == ExitCode.FAILED
    assert caught.value.fix.startswith("check that the file and its folder exist")


def test_an_os_error_opening_the_ledger_is_refused_with_a_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def denied(*args: object, **kwargs: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("horkos.server.context.LedgerStore.create", denied)
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), tmp_path / "ledger.db")
    assert (caught.value.fix, caught.value.exit_code) == (
        "check the ledger's path.",
        ExitCode.FAILED,
    )


def test_the_context_holds_the_rooms_with_the_first_one_open(tmp_path: Path) -> None:
    """open_context loads the rooms, so create_app needs no I/O: the first room is there."""
    context = open_context(loaded_config(tmp_path), tmp_path / "ledger.db")
    context.ledger.close()
    assert list(context.rooms.book.rooms) == ["R-1"]


def test_an_impossible_room_history_stops_the_server(tmp_path: Path) -> None:
    """Horkos never guesses a room's state: the start is refused with the seq, and the ledger
    is closed, so nothing writes to it."""
    ledger = tmp_path / "ledger.db"
    with LedgerStore.create(ledger) as store:
        store.append(NewEvent("room:R-9", "room.ended", "dana", {"reason": None, "via": "x"}))
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), ledger)
    assert (caught.value.code, caught.value.exit_code) == ("rooms.bad-history", ExitCode.FAILED)
    assert "at event 1" in caught.value.what
    assert caught.value.fix.startswith("run horkos ledger check")
    with LedgerStore.open(ledger) as again:  # Closed: a new writer opens it.
        assert again.stats().count == 1


def test_the_context_holds_the_threads_after_the_rooms(tmp_path: Path) -> None:
    """open_context starts the threads after the rooms, deciding under their lock."""
    context = open_context(loaded_config(tmp_path), tmp_path / "ledger.db")
    context.ledger.close()
    assert context.threads.rooms is context.rooms
    assert context.threads.book.threads == {}


def test_an_impossible_thread_history_stops_the_server(tmp_path: Path) -> None:
    """Horkos never guesses a thread's state either: a thread event for a room that doesn't
    exist refuses the start, with the seq, and the ledger is closed."""
    ledger = tmp_path / "ledger.db"
    payload: dict[str, JsonData] = {
        "room": "R-9",
        "thread": "x",
        "title": "X",
        "tags": [],
        "via": "token",
    }
    with LedgerStore.create(ledger) as store:
        store.append(NewEvent("thread:R-9/x", "thread.opened", "dana", payload))
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), ledger)
    assert (caught.value.code, caught.value.exit_code) == ("threads.bad-history", ExitCode.FAILED)
    assert "at event 1" in caught.value.what
    with LedgerStore.open(ledger) as again:  # Closed: a new writer opens it.
        assert again.stats().count == 2  # The event, and the first room opened before it.


def test_request_facts_start_as_plain_http_with_no_client() -> None:
    facts = RequestFacts("abc123")
    assert (facts.request_id, facts.client, facts.scheme, facts.host) == ("abc123", "", "http", "")


@pytest.mark.asyncio
async def test_the_registry_closes_every_open_websocket_with_1001(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    async with client_for(app) as client:
        first = await client.ws_connect("/test/ws")
        second = await client.ws_connect("/test/ws")
        await first.send_str("ping")
        assert (await first.receive()).data == "pong"
        assert len(app[WEBSOCKETS]) == 2
        await app[WEBSOCKETS].close_all()
        for each in (first, second):
            message = await each.receive()
            assert (message.type, message.data, message.extra) == (
                WSMsgType.CLOSE,
                1001,
                "Server stopping",
            )
        await asyncio.sleep(0)
    assert len(app[WEBSOCKETS]) == 0
