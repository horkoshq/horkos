"""decide for a post: every check, its attachments, the retry by Idempotency-Key, and the id the
message takes. The danger in each is a message in the wrong place: an ended room, a completed
thread, twice, or with a file it can't have."""

from collections.abc import Generator
from dataclasses import replace

import pytest

from horkos.files import FileBook, FileRecord
from horkos.ledger import StoredEvent, upcast
from horkos.rooms import End
from horkos.threads import Post
from tests.threads import kit
from tests.threads.books import code, decided, refusal, three_rooms, unchanged, written

KEY = "messages.post:retry-1"


def on_file(seq: int, room: str) -> FileRecord:
    return FileRecord(f"F-{seq}", seq, room, "ab" * 32, 9, "image", "image/png", "bug.png",
                      "dana", "token", 0)  # fmt: skip


FILES = (FileBook().with_record(on_file(12, "R-1")).with_record(on_file(13, "R-1"))
         .with_record(on_file(14, "R-2")))  # fmt: skip
"""F-12 and F-13 in R-1, F-14 in R-2."""


@pytest.fixture
def books(tmp_path_factory: pytest.TempPathFactory) -> Generator[kit.Books]:
    with three_rooms(tmp_path_factory.mktemp("books")) as found:
        yield found


@pytest.mark.parametrize(("room", "thread"), [("R-1", "main"), ("R-1", "open-one"),
                                             ("R-2", "main"), ("2", "PAUSED-talk")])  # fmt: skip
def test_a_post_to_an_open_thread_of_a_live_room(books: kit.Books, room: str, thread: str) -> None:
    """A paused room keeps its messages: delivery is P1.5's to hold back, not posting's."""
    event = written(decided(books, kit.post(room, thread, "  Hello\n")))
    room_id = books.rooms.book.find(room).id  # type: ignore[union-attr]
    assert (event.type, event.stream, event.actor) == (
        "message.posted", f"messages:{room_id}/{thread.lower()}", "dana")  # fmt: skip
    assert event.payload == {"room": room_id, "thread": thread.lower(), "text": "  Hello",
                             "files": [], "via": "token"}  # fmt: skip
    assert event.version == 2


def test_a_post_with_files_holds_their_seqs_in_the_order_sent(books: kit.Books) -> None:
    """The ledger keeps seqs, never ids with today's prefix, in the order the client chose."""
    post = kit.post("R-1", "main", "Hi", files=("f-13", "12"))
    event = written(decided(books, post, files=FILES))
    assert (event.version, event.payload["files"]) == (2, [13, 12])


def test_too_many_files(books: kit.Books) -> None:
    """A message is read whole, so its attachments have a ceiling; 0 turns them off."""
    three = kit.post("R-1", "main", "Hi", files=("12", "13", "14"))
    assert refusal(decided(books, three, None, {"max_files": 2}, FILES)) == (
        "messages.too-many-files",
        422,
        "A message takes at most 2 files, and this one has 3.",
    )
    one = kit.post("R-1", "main", "Hi", files=("12",))
    assert refusal(decided(books, one, None, {"max_files": 0}, FILES)) == (
        "messages.too-many-files", 422,
        "This server takes no attachments: messages.max_files is 0.")  # fmt: skip


def test_a_file_that_isnt_there(books: kit.Books) -> None:
    """A reference that isn't one might be a file's name, so it's never echoed."""
    name = decided(books, kit.post("R-1", "main", "Hi", files=("bug.png",)), files=FILES)
    assert refusal(name) == ("messages.unknown-file", 422,
                             "There's no file by that reference to attach.")  # fmt: skip
    missing = decided(books, kit.post("R-1", "main", "Hi", files=("F-99",)), files=FILES)
    assert refusal(missing) == ("messages.unknown-file", 422, "There's no file F-99 to attach.")
    assert missing.error.fix == ("upload it to the room first (POST /api/rooms/R-1/files), "  # type: ignore[union-attr]
                                 "then attach the id it returns.")  # fmt: skip


def test_one_file_named_twice(books: kit.Books) -> None:
    found = decided(books, kit.post("R-1", "main", "Hi", files=("F-12", "12")), files=FILES)
    assert refusal(found) == ("messages.duplicate-file", 422, "F-12 is attached twice.")


def test_another_rooms_file(books: kit.Books) -> None:
    """A message pointing into another room would let one room read another's files."""
    found = decided(books, kit.post("R-1", "main", "Hi", files=("12", "F-14")), files=FILES)
    assert refusal(found) == ("messages.file-elsewhere", 422, "F-14 belongs to R-2, not R-1.")
    assert found.error.extra == {"file": "F-14", "room": "R-2"}  # type: ignore[union-attr]


def test_the_order_of_the_attachment_checks(books: kit.Books) -> None:
    """Two problems always get one answer: statuses before records, text before the list."""
    ended = kit.post("R-3", "main", "late", files=("F-99",))
    assert code(decided(books, ended, files=FILES)) == "messages.room-ended"
    both = kit.post("R-1", "main", "\n", files=("12", "13"))
    assert code(decided(books, both, None, {"max_files": 1}, FILES)) == "messages.bad-text"


def test_an_ended_room_takes_no_message_in_any_thread(books: kit.Books) -> None:
    for thread in ("main", "was-open"):
        assert refusal(decided(books, kit.post("R-3", thread, "late"))) == (
            "messages.room-ended", 409, "R-3 has ended, so it takes no new message.")  # fmt: skip


def test_a_completed_thread_takes_no_message(books: kit.Books) -> None:
    found = decided(books, kit.post("R-1", "done", "late"))
    assert refusal(found) == ("messages.thread-completed", 409,
                              "R-1/done is completed, so it takes no new message.")  # fmt: skip
    assert found.error.fix == "reopen it first: horkos threads reopen R-1/done."  # type: ignore[union-attr]


def test_a_room_and_thread_that_arent_there(books: kit.Books) -> None:
    assert code(decided(books, kit.post("R-9", "main", "x"))) == "rooms.not-found"
    assert refusal(decided(books, kit.post("R-1", "nope", "x")))[:2] == ("threads.not-found", 404)


def test_text_that_breaks_a_rule(books: kit.Books) -> None:
    assert refusal(decided(books, kit.post("R-1", "main", "\n \n")))[:2] == (
        "messages.bad-text", 422)  # fmt: skip
    long = decided(books, kit.post("R-1", "main", "x" * 101), None, {"max_chars": 100})
    assert code(long) == "messages.bad-text"


def stored(books: kit.Books, text: str = "Hello", thread: str = "main") -> StoredEvent:
    done = books.threads.handle(kit.post("R-1", thread, text, key=KEY))
    assert done.posted is not None
    return done.posted


def test_a_retry_gets_its_message_back(books: kit.Books) -> None:
    """The same room, thread and text after the rules give the message the key posted."""
    first = stored(books)
    again = decided(books, kit.post("r-1", "MAIN", "Hello  \n", key=KEY), first)
    assert unchanged(again) == f"M-{first.seq} was posted by this request already."
    assert again.posted == first  # type: ignore[union-attr]


def test_a_retry_after_the_room_ended_still_gets_its_message(books: kit.Books) -> None:
    """The retry check comes before the status checks: the post landed before the room ended."""
    first = stored(books)
    books.rooms.handle(End(**kit.WHO, room="R-1", reason="Done"))
    assert unchanged(decided(books, kit.post("R-1", "main", "Hello", key=KEY), first))


@pytest.mark.parametrize(
    "other",
    [kit.post("R-1", "main", "Goodbye", key=KEY), kit.post("R-1", "open-one", "Hello", key=KEY),
     kit.post("R-2", "main", "Hello", key=KEY)],
)  # fmt: skip
def test_a_reused_key_with_another_post_is_refused(books: kit.Books, other: Post) -> None:
    first = stored(books)
    assert refusal(decided(books, other, first)) == (
        "messages.key-reused",
        409,
        f"This Idempotency-Key posted M-{first.seq}, with a different room, thread, text or files.",
    )


def test_a_retry_compares_the_files(books: kit.Books) -> None:
    """A key reused with other files is another request; the same files give the message back."""
    books.threads.file_book = lambda: FILES
    first = books.threads.handle(kit.post("R-1", "main", "Hi", files=("12", "13"), key=KEY)).posted
    same = kit.post("R-1", "main", "Hi", files=("F-12", "f-13"), key=KEY)
    assert unchanged(decided(books, same, first, files=FILES))
    for files in (("13", "12"), ("12",), ()):
        other = kit.post("R-1", "main", "Hi", files=files, key=KEY)
        assert code(decided(books, other, first, files=FILES)) == "messages.key-reused"


def test_a_retry_of_a_version_1_post(books: kit.Books) -> None:
    """A post made before attachments existed, read through the upcaster, still comes back."""
    first = stored(books)
    old = {name: value for name, value in first.payload.items() if name != "files"}
    previous = upcast(replace(first, version=1, payload=old, recorded_version=1))
    assert unchanged(decided(books, kit.post("R-1", "main", "Hello", key=KEY), previous))


def test_a_key_on_an_event_that_isnt_a_message_is_reused(books: kit.Books) -> None:
    other = books.store.reader.get(1)
    assert other is not None
    assert code(decided(books, kit.post("R-1", "main", "x", key=KEY), other)) == (
        "messages.key-reused"
    )


def test_the_prefix_names_the_message_in_words(books: kit.Books) -> None:
    first = stored(books)
    again = decided(books, kit.post("R-1", "main", "Hello", key=KEY), first, {"id_prefix": "MSG"})
    assert unchanged(again) == f"MSG-{first.seq} was posted by this request already."
