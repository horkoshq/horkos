"""Messages read from the ledger: a thread's page newest first through its own stream, one by id,
and the newest. The danger is a message shown in the wrong thread, skipped, or a non-message
event taken for one."""

from pathlib import Path

import pytest

from horkos.ledger import NewEvent, StoredEvent
from horkos.rooms import Create
from horkos.threads.messages import message_page, message_seq, newest_message, one_message
from tests.threads import kit


def test_pages_walk_a_thread_newest_first_with_no_gap_or_repeat(tmp_path: Path) -> None:
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        books.threads.handle(kit.open_thread("R-1", "Other"))
        mine: list[StoredEvent | None] = []
        for number in range(7):
            mine.append(books.threads.handle(kit.post("R-1", "main", f"m{number}")).posted)
            books.threads.handle(kit.post("R-1", "other", f"o{number}"))
        main = books.threads.book.thread(books.rooms.book, "R-1", "main", "Main")
        assert main is not None
        seen: list[StoredEvent] = []
        before: int | None = None
        while True:
            page = message_page(books.store.reader, main, 3, before)
            seen += page.messages
            if page.cursor is None:
                break
            before = page.cursor
        assert seen == list(reversed(mine))
        assert newest_message(books.store.reader, main) == mine[-1]
        other = books.threads.book.threads[("R-1", "other")]
        assert message_page(books.store.reader, other).messages[0].payload["text"] == "o6"


def test_a_thread_with_no_messages(tmp_path: Path) -> None:
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        main = books.threads.book.thread(books.rooms.book, "R-1", "main", "Main")
        assert main is not None
        assert newest_message(books.store.reader, main) is None
        assert message_page(books.store.reader, main).messages == ()


def test_one_message_by_seq_is_only_ever_a_message(tmp_path: Path) -> None:
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        posted = books.threads.handle(kit.post("R-1", "main", "Hi")).posted
        assert posted is not None
        assert one_message(books.store.reader, posted.seq) == posted
        assert one_message(books.store.reader, 1) is None  # room.created
        assert one_message(books.store.reader, 999) is None


def test_another_event_in_a_messages_stream_is_skipped(tmp_path: Path) -> None:
    """Only this code writes the stream; a ledger written by anything else can't fake one."""
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        books.store.append(NewEvent("messages:R-1/main", "note.added", "eve", {"text": "fake"}))
        main = books.threads.book.thread(books.rooms.book, "R-1", "main", "Main")
        assert main is not None
        assert message_page(books.store.reader, main).messages == ()


@pytest.mark.parametrize(
    ("reference", "seq"),
    [("M-1042", 1042), ("m-1042", 1042), ("1042", 1042), ("M-1", 1), ("R-1042", None),
     ("MM-1042", None), ("M-01", None), ("M-0", None), ("M-", None), ("-5", None), ("M-x", None),
     ("", None), ("M-١٢", None), ("M-" + "9" * 20, None)],
)  # fmt: skip
def test_a_message_reference(reference: str, seq: int | None) -> None:
    """The id with the current prefix in any case, or the number alone, and nothing else."""
    assert message_seq(reference, "M") == seq
