"""context.py: opening the ledger for the server, the request facts, and the WebSocket registry."""

import asyncio
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from aiohttp import WSMsgType

from horkos.output import ExitCode
from horkos.server import ServeError
from horkos.server.context import WEBSOCKETS, RequestFacts, open_context
from tests.ledger.migrations.fakes import make_v1_ledger, use_fake_versions
from tests.server.conftest import Logs
from tests.server.kit import client_for, loaded_config, make_app


def test_no_state_folder_and_no_ledger_is_refused(tmp_path: Path) -> None:
    loaded = loaded_config(tmp_path)
    paths = loaded.config.paths.model_copy(update={"state": None})
    stateless = replace(loaded, config=loaded.config.model_copy(update={"paths": paths}))
    with pytest.raises(ServeError) as caught:
        open_context(stateless, None, tmp_path)
    assert caught.value.what == "No state folder for the ledger: paths.state isn't set."
    assert "--ledger PATH" in caught.value.fix


def test_the_ledger_is_made_in_an_owner_only_state_folder(tmp_path: Path) -> None:
    context = open_context(loaded_config(tmp_path), None, tmp_path)
    context.ledger.close()
    ledger = tmp_path / "state" / "ledger.db"
    assert ledger.is_file()
    if sys.platform != "win32":
        assert oct(ledger.parent.stat().st_mode & 0o777) == "0o700"


def test_an_older_ledger_is_migrated_and_the_backup_logged(
    tmp_path: Path, logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_fake_versions(monkeypatch)
    ledger = make_v1_ledger(tmp_path / "ledger.db", 3)
    context = open_context(loaded_config(tmp_path), ledger, tmp_path)
    context.ledger.close()
    (line,) = logs.lines()
    assert line["message"] == "Migrated the ledger"
    assert (line["from_version"], line["to_version"]) == (1, 3)
    assert line["backup"] == str(tmp_path / "ledger.db.v1.bak")
    assert (tmp_path / "ledger.db.v1.bak").is_file()


def test_a_newer_ledger_stops_the_server_with_the_fix(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.db"
    open_context(loaded_config(tmp_path), ledger, tmp_path).ledger.close()
    with sqlite3.connect(ledger) as connection:
        connection.execute("PRAGMA user_version = 99")
    connection.close()
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), ledger, tmp_path)
    assert "from a newer Horkos" in caught.value.what
    assert caught.value.fix.startswith("update Horkos")
    assert caught.value.code == ExitCode.FAILED


def test_a_ledger_that_cant_be_made_is_refused(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), blocker / "ledger.db", tmp_path)
    assert caught.value.fix == "check the ledger's path."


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
