"""decide for a post: every check, the retry by Idempotency-Key, and the id the message takes.
The danger in each is a message in the wrong place: an ended room, a completed thread, or twice."""

from collections.abc import Generator

import pytest

from horkos.ledger import StoredEvent
from horkos.rooms import End
from horkos.threads import Post
from tests.threads import kit
from tests.threads.books import code, decided, refusal, three_rooms, unchanged, written

KEY = "messages.post:retry-1"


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
                             "via": "token"}  # fmt: skip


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
        f"This Idempotency-Key posted M-{first.seq}, with a different room, thread or text.",
    )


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
