"""decide for opening a thread: the id given or made, the room's status, max_open with main
counted, the tag rules, and retries by Idempotency-Key."""

from collections.abc import Generator

import pytest

from horkos.rooms import Create, End
from horkos.threads import Refused
from tests.threads import kit
from tests.threads.books import code, decided, refusal, three_rooms, unchanged, written

KEY = "threads.open:retry-1"


@pytest.fixture
def books(tmp_path_factory: pytest.TempPathFactory) -> Generator[kit.Books]:
    with three_rooms(tmp_path_factory.mktemp("books")) as found:
        yield found


def test_an_opening_writes_the_thread_with_its_made_id(books: kit.Books) -> None:
    event = written(decided(books, kit.open_thread("R-1", " Checkout  API ", tags=("b", "a", "b"))))
    assert (event.type, event.stream, event.actor, event.key) == (
        "thread.opened", "thread:R-1/checkout-api", "dana", None)  # fmt: skip
    assert event.payload == {"room": "R-1", "thread": "checkout-api", "title": "Checkout API",
                             "tags": ["a", "b"], "via": "token"}  # fmt: skip


def test_a_paused_room_takes_new_threads_and_an_ended_one_doesnt(books: kit.Books) -> None:
    assert written(decided(books, kit.open_thread("R-2", "Keys"))).stream == "thread:R-2/keys"
    assert refusal(decided(books, kit.open_thread("R-3", "Late"))) == (
        "threads.room-ended", 409, "R-3 has ended, so its threads can't change.")  # fmt: skip


def test_a_made_id_never_reuses_one_open_or_completed(books: kit.Books) -> None:
    """done is completed in R-1: a new Done is done-2, since done's messages name done."""
    assert written(decided(books, kit.open_thread("R-1", "Done"))).payload["thread"] == "done-2"
    assert written(decided(books, kit.open_thread("R-1", "Main"))).payload["thread"] == "thread"


def test_a_given_id_is_kept_or_refused_never_changed(books: kit.Books) -> None:
    given = kit.open_thread("R-1", "Docs", id="docs-v2")
    assert written(decided(books, given)).payload["thread"] == "docs-v2"
    taken = kit.open_thread("R-1", "Docs", id="done")
    assert refusal(decided(books, taken)) == (
        "threads.id-taken",
        409,
        "R-1 has a thread done already: ids are never reused, even after a thread is completed.",
    )
    assert code(decided(books, kit.open_thread("R-1", "Docs", id="main"))) == "threads.bad-id"
    assert code(decided(books, kit.open_thread("R-1", "Docs", id="Docs"))) == "threads.bad-id"
    long = kit.open_thread("R-1", "Docs", id="a" * 9)
    assert code(decided(books, long, id_max_chars=8)) == "threads.bad-id"


def test_ids_are_per_room(books: kit.Books) -> None:
    """open-one is R-1's; R-2 may have its own."""
    assert written(decided(books, kit.open_thread("R-2", "Open one"))).payload["thread"] == (
        "open-one"
    )


def test_max_open_counts_main(books: kit.Books) -> None:
    """R-1 has main and open-one open. 1 means main only."""
    assert written(decided(books, kit.open_thread("R-1", "Third"), max_open=3)) is not None
    found = refusal(decided(books, kit.open_thread("R-1", "Third"), max_open=2))
    assert found == ("threads.too-many-open", 409,
                     "Can't open a thread in R-1: R-1 has 2 open threads (main, open-one), main "
                     "included, and threads.max_open allows 2.")  # fmt: skip
    assert code(decided(books, kit.open_thread("R-2", "x"), max_open=1)) == (
        "threads.too-many-open"
    )


def test_too_many_open_names_ten_and_counts_the_rest(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    with kit.books_in(tmp_path_factory.mktemp("many")) as many:
        many.rooms.handle(Create(**kit.WHO))
        for number in range(12):
            many.threads.handle(kit.open_thread("R-1", f"T{number}"))
        found = decided(many, kit.open_thread("R-1", "One more"), max_open=13)
        assert isinstance(found, Refused)
        error = found.error
    assert error.what.startswith("Can't open a thread in R-1: R-1 has 13 open threads (main, t0,")
    assert "t8 and 3 more), main included" in error.what
    assert error.extra["open"] == ["main", *(f"t{n}" for n in range(9))]


def test_tags_on_opening(books: kit.Books) -> None:
    vocabulary = ["backend", "release"]
    assert written(decided(books, kit.open_thread("R-1", "x", tags=("release",)), tags=vocabulary))
    assert code(decided(books, kit.open_thread("R-1", "x", tags=("ops",)), tags=vocabulary)) == (
        "threads.unknown-tag"
    )
    two = kit.open_thread("R-1", "x", tags=("a", "b"))
    assert refusal(decided(books, two, max_tags=1))[2] == (
        "That gives R-1/x 2 tags, and threads.max_tags allows 1."
    )
    assert code(decided(books, kit.open_thread("R-1", "x", tags=("A",)))) == "threads.bad-tag"


def test_a_retry_gets_the_thread_it_opened(books: kit.Books) -> None:
    """The danger: a retried request opening a second thread."""
    first = books.threads.handle(kit.open_thread("R-1", "Checkout", tags=("api",), key=KEY))
    assert decided(books, kit.open_thread("R-1", "Checkout", tags=("api",), key=KEY)) == decided(
        books, kit.open_thread("r-1", " Checkout ", tags=("api", "api"), key=KEY)
    )
    assert unchanged(decided(books, kit.open_thread("1", "Checkout", tags=("api",), key=KEY))) == (
        "R-1/checkout was opened by this request already."
    )
    same_id = kit.open_thread("R-1", "Checkout", tags=("api",), id="checkout", key=KEY)
    assert unchanged(decided(books, same_id)).startswith("R-1/checkout was opened")
    books.threads.handle(kit.rename("R-1", "checkout", "Renamed since"))
    assert unchanged(decided(books, kit.open_thread("R-1", "Checkout", tags=("api",), key=KEY)))
    assert first.thread.id == "checkout"


def test_a_retry_after_the_room_ended_still_gets_its_thread(books: kit.Books) -> None:
    """The retry check comes before the room's status, so a request whose answer was lost as the
    room ended learns it landed."""
    books.threads.handle(kit.open_thread("R-2", "Late", key=KEY))
    books.rooms.handle(End(**kit.WHO, room="R-2", reason="Done"))
    assert unchanged(decided(books, kit.open_thread("R-2", "Late", key=KEY))).startswith("R-2/late")


@pytest.mark.parametrize(
    "other",
    [
        kit.open_thread("R-1", "Other", tags=("api",), key=KEY),
        kit.open_thread("R-1", "Checkout", key=KEY),
        kit.open_thread("R-1", "Checkout", tags=("api",), id="elsewhere", key=KEY),
        kit.open_thread("R-2", "Checkout", tags=("api",), key=KEY),
    ],
)
def test_a_reused_key_with_another_request_is_refused(books: kit.Books, other: object) -> None:
    books.threads.handle(kit.open_thread("R-1", "Checkout", tags=("api",), key=KEY))
    assert refusal(decided(books, other)) == (  # type: ignore[arg-type]
        "threads.key-reused",
        409,
        "This Idempotency-Key opened R-1/checkout, with a different room, title, id or tags.",
    )
