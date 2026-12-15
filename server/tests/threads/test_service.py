"""ThreadService: one writer, deciding under the rooms' lock, telling its listeners in order, and
writing exactly one event for a change and none otherwise."""

import json
import threading
from pathlib import Path
from typing import cast

import pytest

from horkos.files import FileBook, FileRecord
from horkos.ledger import NewEvent
from horkos.rooms import Create, End, RoomChange
from horkos.threads import ThreadChange, ThreadError
from tests.log_kit import Logs
from tests.threads import kit


def test_a_change_writes_one_event_and_evolves_the_book(tmp_path: Path) -> None:
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        before = books.store.reader.last_seq()
        done = books.threads.handle(kit.open_thread("R-1", "Checkout API"))
        assert (done.changed, done.message) == (True, "Opened R-1/checkout-api.")
        assert done.event is not None
        assert done.event.seq == before + 1
        assert books.threads.book.threads[("R-1", "checkout-api")] == done.thread
        same = books.threads.handle(kit.rename("R-1", "checkout-api", "Checkout API"))
        assert (same.changed, same.event, same.message) == (
            False, None, "R-1/checkout-api has that title already.")  # fmt: skip
        assert books.store.reader.last_seq() == before + 1


def test_a_post_writes_its_message_and_leaves_the_book(tmp_path: Path) -> None:
    """Messages are a log: the book never holds one, and posting never moves a revision."""
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        book = books.threads.book
        done = books.threads.handle(kit.post("R-1", "main", "Hello", key="messages.post:a"))
        assert done.posted is not None
        assert done.posted == done.event
        assert done.message == f"Posted M-{done.posted.seq} to R-1/main."
        assert books.threads.book is book
        again = books.threads.handle(kit.post("R-1", "main", "Hello", key="messages.post:a"))
        assert (again.changed, again.posted, again.event) == (False, done.posted, None)


def test_a_refusal_raises_and_writes_nothing(tmp_path: Path) -> None:
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        before = books.store.reader.last_seq()
        with pytest.raises(ThreadError, match="R-1 has no thread nope"):
            books.threads.handle(kit.post("R-1", "nope", "Hello"))
        assert books.store.reader.last_seq() == before


def test_listeners_are_told_in_order_and_one_that_raises_doesnt_stop_the_next(
    tmp_path: Path,
) -> None:
    told: list[tuple[str, str, str]] = []

    def first(change: ThreadChange) -> None:
        told.append(("first", change.event.type, change.after.ref))

    def broken(change: ThreadChange) -> None:
        raise RuntimeError("the live view fell over")

    def last(change: ThreadChange) -> None:
        told.append(("last", change.event.type, change.after.ref))

    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        for listener in (first, broken, last):
            books.threads.subscribe(listener)
        opened = books.threads.handle(kit.open_thread("R-1", "API"))
        books.threads.handle(kit.post("R-1", "api", "Hi"))
        books.threads.handle(kit.rename("R-1", "api", "API"))  # Unchanged: no one is told.
    assert told == [
        ("first", "thread.opened", "R-1/api"),
        ("last", "thread.opened", "R-1/api"),
        ("first", "message.posted", "R-1/api"),
        ("last", "message.posted", "R-1/api"),
    ]
    assert opened.thread.ref == "R-1/api"


def test_a_room_listener_can_call_the_thread_service_without_deadlock(tmp_path: Path) -> None:
    """ADR-0011: the room's lock is re-entrant, so a room listener that posts, as a later unit
    may, runs while the room service still holds it."""
    with kit.books_in(tmp_path) as books:
        posted: list[str] = []

        def note(change: RoomChange) -> None:
            if change.event.type == "room.created":
                done = books.threads.handle(kit.post(change.after.id, "main", "Room opened."))
                posted.append(done.message)

        books.rooms.subscribe(note)
        worker = threading.Thread(target=books.rooms.handle, args=(Create(**kit.WHO),))
        worker.start()
        worker.join(10)
        assert not worker.is_alive(), "deadlocked"
    assert len(posted) == 1
    assert posted[0].startswith("Posted M-")
    assert posted[0].endswith(" to R-1/main.")


def test_a_post_cant_land_after_its_room_ended(tmp_path: Path) -> None:
    """The service reads the room's status under the room's lock: once ended, no post."""
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        books.rooms.handle(End(**kit.WHO, room="R-1", reason="Done"))
        with pytest.raises(ThreadError, match="R-1 has ended"):
            books.threads.handle(kit.post("R-1", "main", "late"))


def test_a_retry_of_a_post_stored_at_version_1_gets_its_message_back(tmp_path: Path) -> None:
    """find_key returns the event as stored: unless it's upcast before decide, a retry of a post
    made before attachments would compare against no files at all, and be refused."""
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        old = {"room": "R-1", "thread": "main", "text": "Hello", "via": "token"}
        with books.store.transaction() as work:
            first = work.append(NewEvent("messages:R-1/main", "message.posted", "dana", old, 1,
                                         "messages.post:old"))  # fmt: skip
        again = books.threads.handle(kit.post("R-1", "main", "Hello", key="messages.post:old"))
    assert again.changed is False
    assert again.posted is not None
    assert (again.posted.seq, again.posted.recorded_version) == (first.seq, 1)
    assert again.posted.payload["files"] == []


def test_a_post_logs_how_many_files_and_never_which(tmp_path: Path, logs: Logs) -> None:
    """A file's id list or name in a log would say what a room holds to anyone reading logs."""
    record = FileRecord("F-901", 901, "R-1", "ab" * 32, 9, "image", "image/png",
                        "quokka-secret-plan.png", "dana", "token", 0)  # fmt: skip
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        books.threads.file_book = lambda: FileBook().with_record(record)
        books.threads.handle(kit.post("R-1", "main", "Hello", files=("F-901",)))
    fields = cast(dict[str, object], logs.one("messages.posted")["fields"])
    assert fields["files"] == 1
    every = json.dumps(logs.lines())
    assert "F-901" not in every
    assert "quokka-secret-plan" not in every
