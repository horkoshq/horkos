"""RoomService: one writer, its outcomes, what it writes, and its listeners."""

from pathlib import Path
from typing import Any, cast

import pytest

from horkos.ledger import Transaction
from horkos.rooms import RoomChange, RoomError, load_book
from tests.log_kit import Logs
from tests.rooms import kit
from tests.rooms.kit import room_events


def test_a_change_returns_the_room_and_the_event_it_wrote(tmp_path: Path) -> None:
    """The danger: a caller told something changed without the room or the record to show."""
    with kit.service_in(tmp_path) as service:
        made = service.handle(kit.create(title="Search"))
        assert (made.changed, made.message, made.room.id, made.room.title) == (
            True, "Opened R-1.", "R-1", "Search")  # fmt: skip
        assert made.event is not None
        assert made.event.seq == made.room.revision == 1
        paused = service.handle(kit.pause("1", reason="Keys"))
        assert (paused.message, paused.room.status, paused.room.changed.reason) == (
            "Paused R-1.", "paused", "Keys")  # fmt: skip
        assert service.book.rooms["R-1"] == paused.room


def test_unchanged_and_refused_actions_write_nothing(tmp_path: Path) -> None:
    """The danger: a no-op or a refusal that still lands in the ledger, so the record says
    something happened that didn't."""
    with kit.service_in(tmp_path) as service:
        service.handle(kit.create())
        service.handle(kit.pause("R-1"))
        before = room_events(service.store)
        again = service.handle(kit.pause("R-1"))
        assert (again.changed, again.message, again.event) == (False, "R-1 is paused already.",
                                                               None)  # fmt: skip
        with pytest.raises(RoomError) as caught:
            service.handle(kit.end("R-1"))
        assert caught.value.code == "rooms.reason-required"
        assert room_events(service.store) == before


def test_a_rolled_back_create_gives_its_number_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The danger: a write that fails half way leaving a gap in room numbers, or a book that
    holds a room the ledger doesn't."""
    with kit.service_in(tmp_path) as service:
        real = Transaction.append

        def fail_once(work: Transaction, event: Any) -> Any:
            monkeypatch.setattr(Transaction, "append", real)
            raise OSError("the disk went away")

        monkeypatch.setattr(Transaction, "append", fail_once)
        with pytest.raises(OSError, match="disk"):
            service.handle(kit.create())
        assert not service.book.rooms
        assert service.handle(kit.create()).room.id == "R-1"
        assert load_book(service.store.reader) == service.book


def test_listeners_hear_each_change_once_in_order_with_before_and_after(tmp_path: Path) -> None:
    """The danger: the live view (P1.3-3) missing a change, seeing one twice, or out of order."""
    heard: list[tuple[str, RoomChange]] = []
    with kit.service_in(tmp_path) as service:
        service.subscribe(lambda change: heard.append(("first", change)))
        service.subscribe(lambda change: heard.append(("second", change)))
        made = service.handle(kit.create()).room
        service.handle(kit.pause("R-1"))
        service.handle(kit.pause("R-1"))  # Unchanged: no one is told.
        with pytest.raises(RoomError):
            service.handle(kit.resume("R-9"))
        assert [name for name, _ in heard] == ["first", "second", "first", "second"]
        created, paused = heard[0][1], heard[2][1]
        assert (created.before, created.after, created.event.type) == (None, made, "room.created")
        assert paused.before == made
        assert paused.after == service.book.rooms["R-1"]
        assert paused.event.seq == 2


def test_a_listener_that_raises_is_logged_and_the_change_stands(tmp_path: Path, logs: Logs) -> None:
    """The danger: a bug in one subscriber undoing a change the ledger holds, or keeping the
    others from hearing of it."""
    heard: list[str] = []

    def broken(change: RoomChange) -> None:
        raise RuntimeError("the live view fell over")

    with kit.service_in(tmp_path) as service:
        service.subscribe(broken)
        service.subscribe(lambda change: heard.append(change.after.id))
        done = service.handle(kit.create())
        assert done.changed
        assert heard == ["R-1"]
        assert len(room_events(service.store)) == 1
    record = logs.one("rooms.listener_failed")
    error = cast(dict[str, object], record["error"])
    assert record["level"] == "error"
    assert len(str(error["id"])) == 8
    assert "broken" in str(error["affected"])
    assert "R-1" in str(error["affected"])
    assert error["action"] == "kept the change and told the next listener"
    assert cast(dict[str, object], record["fields"])["room"] == "R-1"


def test_open_first_only_with_an_empty_book_and_start_with_one(tmp_path: Path) -> None:
    """The danger: a first room opened again, or opened when the operator asked for none."""
    with kit.service_in(tmp_path, start_with_one=False) as service:
        assert service.open_first() is None
        assert not service.book.rooms
        service.settings = kit.settings()
        first = service.open_first()
        assert first is not None
        assert (first.room.created.by, first.room.created.via) == ("horkos", "horkos")
        assert service.open_first() is None
