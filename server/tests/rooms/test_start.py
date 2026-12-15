"""start_rooms and open_context: the rooms as the server starts, the first room, and the history
it refuses to guess at."""

from pathlib import Path
from typing import Any, cast

import pytest

from horkos.ledger import LedgerStore, NewEvent
from horkos.output import ExitCode
from horkos.rooms import ReplayError, start_rooms
from horkos.server import ServeError
from horkos.server.context import open_context
from tests.log_kit import Logs
from tests.rooms import kit
from tests.rooms.kit import room_events
from tests.server.kit import loaded_config


def start(path: Path, **fields: Any) -> tuple[LedgerStore, Any]:
    store = LedgerStore.open(path) if path.exists() else LedgerStore.create(path)
    return store, start_rooms(store, kit.settings(**fields), kit.FakeClock(), kit.ZONE)


def fields(record: dict[str, object]) -> dict[str, object]:
    return cast(dict[str, object], record["fields"])


def test_the_first_room_is_opened_once_by_horkos(tmp_path: Path, logs: Logs) -> None:
    """The danger: a new ledger with no room to work in, or a first room with no author."""
    store, service = start(tmp_path / "ledger.db")
    with store:
        first = service.book.rooms["R-1"]
        assert (first.title, first.status, first.created.by, first.created.via) == (
            "Room 1", "active", "horkos", "horkos")  # fmt: skip
        assert [each.key for each in room_events(store)] == ["rooms.first-room"]
    assert fields(logs.one("rooms.first_created"))["room"] == "R-1"
    loaded = logs.one("rooms.loaded")
    assert loaded["message"] == "Read 1 room: 1 active, 0 paused, 0 ended."
    assert fields(loaded) == {"rooms": 1, "active": 1, "paused": 0, "ended": 0}


def test_not_again_after_a_restart_nor_after_every_room_ended(tmp_path: Path) -> None:
    """The danger: a first room reappearing at each start, or once the operator ended them all."""
    path = tmp_path / "ledger.db"
    store, service = start(path)
    with store:
        service.handle(kit.end("R-1", reason="Done"))
    for _ in range(2):
        store, service = start(path)
        with store:
            assert list(service.book.rooms) == ["R-1"]
            assert len(room_events(store)) == 2


def test_never_with_start_with_one_false(tmp_path: Path, logs: Logs) -> None:
    """The danger: a room the operator said not to open."""
    store, service = start(tmp_path / "ledger.db", start_with_one=False)
    with store:
        assert not service.book.rooms
        assert room_events(store) == []
    assert not logs.events("rooms.first_created")
    assert logs.one("rooms.loaded")["message"] == "Read 0 rooms: 0 active, 0 paused, 0 ended."


def test_a_lowered_limit_warns_and_pauses_nothing(tmp_path: Path, logs: Logs) -> None:
    """The danger: lowering max_active silently pausing a room, or passing without a word."""
    path = tmp_path / "ledger.db"
    store, service = start(path, max_active=2)
    with store:
        service.handle(kit.create())
    store, service = start(path, max_active=1)
    with store:
        assert [room.status for room in service.book.rooms.values()] == ["active", "active"]
    record = logs.one("rooms.over_limit")
    assert record["level"] == "warning"
    assert fields(record) == {"active": ["R-1", "R-2"], "max_active": 1}
    assert str(record["message"]).startswith("2 rooms are active, and rooms.max_active allows 1")


def impossible(path: Path) -> None:
    """A ledger whose room history can't have happened: a pause of a room never opened. No
    Horkos code writes one, so it's a raw append."""
    with LedgerStore.create(path) as store:
        store.append(NewEvent("room:R-9", "room.paused", "dana", {"reason": None, "via": "token"}))


def test_an_impossible_history_raises_with_its_seq(tmp_path: Path) -> None:
    """The danger: Horkos guessing a room's state from a history that can't be right."""
    path = tmp_path / "ledger.db"
    impossible(path)
    with LedgerStore.open(path) as store, pytest.raises(ReplayError) as caught:
        start_rooms(store, kit.settings(), kit.FakeClock(), kit.ZONE)
    assert caught.value.seq == 1
    assert caught.value.what == ("The ledger's room history is impossible at event 1: it "
                                 "changes room:R-9, a room that doesn't exist.")  # fmt: skip


def test_the_server_stops_on_an_impossible_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: the server starting on a room history it can't trust, or leaving the ledger
    open when it refuses."""
    impossible(tmp_path / "ledger.db")
    closed: list[LedgerStore] = []
    real = LedgerStore.close

    def close(store: LedgerStore) -> None:
        closed.append(store)
        real(store)

    monkeypatch.setattr(LedgerStore, "close", close)
    with pytest.raises(ServeError) as caught:
        open_context(loaded_config(tmp_path), tmp_path / "ledger.db")
    error = caught.value
    assert (error.code, error.exit_code) == ("rooms.bad-history", ExitCode.FAILED)
    assert "event 1" in error.what
    assert error.fix.startswith("run horkos ledger check")
    assert len(closed) == 1


def test_open_context_loads_the_rooms(tmp_path: Path) -> None:
    """The danger: a server whose routes find no rooms, or rooms built apart from the ledger."""
    context = open_context(loaded_config(tmp_path), tmp_path / "ledger.db")
    try:
        assert list(context.rooms.book.rooms) == ["R-1"]
        assert context.rooms.store is context.ledger
    finally:
        context.ledger.close()
