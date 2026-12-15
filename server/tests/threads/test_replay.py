"""load_threads and start_threads: the book rebuilt from thread events alone, a page at a time,
and the server's start with its log line and its refusal of an impossible history."""

from pathlib import Path

import pytest

from horkos.json_data import JsonData
from horkos.ledger import LedgerStore, NewEvent
from horkos.rooms import Create, load_book, start_rooms
from horkos.threads import ReplayError, load_threads, start_threads
from tests.log_kit import Logs
from tests.rooms import kit as rooms_kit
from tests.threads import kit


def test_the_book_rebuilds_from_thread_events_in_small_pages(tmp_path: Path) -> None:
    """Page boundaries must never drop or repeat an event."""
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        for number in range(5):
            books.threads.handle(kit.open_thread("R-1", f"T{number}"))
            books.threads.handle(kit.post("R-1", f"t{number}", "Hi"))
        books.threads.handle(kit.complete("R-1", "t2"))
        rooms = load_book(books.store.reader)
        for size in (1, 2, 3, 1000):
            assert load_threads(books.store.reader, rooms, size) == books.threads.book


def test_messages_are_never_replayed(tmp_path: Path) -> None:
    """A message.posted in a thread's lifecycle stream would be refused if replay read it: it
    reads thread.* only, so a ledger full of messages costs start nothing."""
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        for _ in range(20):
            books.threads.handle(kit.post("R-1", "main", "Hi"))
        assert load_threads(books.store.reader, books.rooms.book).threads == {}


def test_start_logs_the_counts(tmp_path: Path, logs: Logs) -> None:
    clock = kit.FakeClock()
    store = LedgerStore.create(tmp_path / "ledger.db", clock=clock)
    try:
        rooms = start_rooms(store, rooms_kit.settings(), clock, rooms_kit.ZONE)
        service = start_threads(store, rooms, kit.settings(), clock, kit.no_files)
        service.handle(kit.open_thread("R-1", "A"))
        service.handle(kit.open_thread("R-1", "B"))
        service.handle(kit.complete("R-1", "b"))
        again = start_threads(store, rooms, kit.settings(), clock, kit.no_files)
    finally:
        store.close()
    assert again.book == service.book
    first, second = logs.events("threads.loaded")
    assert first["message"] == "Read 0 threads: 0 open, 0 completed."
    assert second["message"] == "Read 2 threads: 1 open, 1 completed."
    assert second["fields"] == {"threads": 2, "open": 1, "completed": 1}


def test_start_refuses_an_impossible_history(tmp_path: Path) -> None:
    """Horkos never guesses: a thread event for a room that was never opened stops the start."""
    clock = kit.FakeClock()
    store = LedgerStore.create(tmp_path / "ledger.db", clock=clock)
    try:
        payload: dict[str, JsonData] = {
            "room": "R-7",
            "thread": "x",
            "title": "X",
            "tags": [],
            "via": "token",
        }
        with store.transaction() as work:
            seq = work.append(NewEvent("thread:R-7/x", "thread.opened", "dana", payload)).seq
        rooms = start_rooms(store, rooms_kit.settings(start_with_one=False), clock, rooms_kit.ZONE)
        with pytest.raises(ReplayError) as refused:
            start_threads(store, rooms, kit.settings(), clock, kit.no_files)
    finally:
        store.close()
    assert refused.value.seq == seq
    assert "it's for R-7, a room that doesn't exist" in refused.value.what
