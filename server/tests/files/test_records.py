"""decide and evolve for file records: each step of the order of checks, which of two adjacent
steps wins, the quota at its edge, check_fits, purity, and every impossible history refused.

The books, made through the real services, quota 1000 bytes:

    R-1  active   A, 600 bytes, as a.png, key k1
    R-2  paused   nothing
    R-3  ended    B, 100 bytes, as b.png, key k3, recorded before it ended
"""

from collections.abc import Generator
from dataclasses import replace
from pathlib import Path

import pytest

from horkos.files import (
    FileBook,
    FileRefused,
    ReplayError,
    Settings,
    check_fits,
    decide,
    evolve,
    upload_key,
)
from horkos.files.decide import Decision, Refused, Unchanged, Write
from horkos.files.upload import Stored
from horkos.ledger import StoredEvent
from horkos.rooms import Create, End, Pause, RoomError
from tests.files.records_kit import WHO, Books, books_in, record, stored

A, B = stored("a" * 600, "a.png"), stored("b" * 100, "b.png")
QUOTA = Settings(1000, "F")


@pytest.fixture
def books(tmp_path: Path) -> Generator[Books]:
    with books_in(tmp_path) as made:
        for _ in range(3):
            made.rooms.handle(Create(**WHO))
        made.files.handle(record("R-1", A, "k1"))
        made.files.handle(record("R-3", B, "k3"))
        made.rooms.handle(Pause(**WHO, room="R-2"))
        made.rooms.handle(End(**WHO, room="R-3", reason="Shipped"))
        yield made


def decided(books: Books, room: str, file: Stored, key: str | None = None,
            settings: Settings = QUOTA) -> Decision:  # fmt: skip
    return decide(books.rooms.book, books.files.book, record(room, file, key), settings)


def refusal(decision: Decision) -> tuple[str, int, str]:
    assert isinstance(decision, Refused), decision
    return decision.error.code, decision.error.status, decision.error.what


def unchanged(decision: Decision) -> str:
    assert isinstance(decision, Unchanged), decision
    return decision.message


def test_each_step_of_the_order_has_its_outcome(books: Books) -> None:
    """The danger: a refusal with the wrong code, status or words, or a write that's wrong."""
    a = books.files.book.in_room("R-1")[0]
    assert refusal(decided(books, "R-9", A)) == ("rooms.not-found", 404, "There's no room R-9.")
    assert unchanged(decided(books, "r-1", A, "k1")) == f"{a.id} was recorded by this request " \
        "already."  # fmt: skip
    assert refusal(decided(books, "R-1", replace(A, name="other.png"), "k1")) == (
        "files.key-reused", 409, f"This Idempotency-Key recorded {a.id}, with a different room, "
        "file or name.")  # fmt: skip
    ended = "R-3 has ended, so it takes no new file."
    assert refusal(decided(books, "R-3", A)) == ("files.room-ended", 409, ended)
    assert unchanged(decided(books, "R-1", A)) == f"R-1 has a.png already, as {a.id}."
    assert refusal(decided(books, "R-1", stored("c" * 401))) == (
        "files.room-full", 413, "R-1 holds 0.0006 MiB (600 bytes) of files.room_quota_bytes, "
        "0.001 MiB (1000 bytes), so this file, 0.0004 MiB (401 bytes), doesn't fit.")  # fmt: skip
    write = decided(books, "2", B, "new")
    assert isinstance(write, Write)
    assert (write.event.stream, write.event.type, write.event.actor, write.event.key) == (
        "files:R-2", "file.uploaded", "dana", "files.upload:new")  # fmt: skip
    assert write.event.payload == {"room": "R-2", "sha256": B.sha256, "size": 100,
                                   "kind": "image", "media_type": "image/png", "name": "b.png",
                                   "via": "token"}  # fmt: skip


def test_a_missing_room_wins_over_a_seen_key(books: Books) -> None:
    """Steps 1 and 2: a key's record never answers for a room that isn't there."""
    assert refusal(decided(books, "R-9", A, "k1"))[0] == "rooms.not-found"


def test_a_retry_wins_over_an_ended_room(books: Books) -> None:
    """Steps 2 and 3: an upload that landed just before its room ended gets its record back on
    a retry, and a reused key is told so, not that the room ended."""
    assert unchanged(decided(books, "R-3", B, "k3")).endswith("by this request already.")
    assert refusal(decided(books, "R-3", A, "k3"))[0] == "files.key-reused"


def test_an_ended_room_wins_over_a_file_it_has(books: Books) -> None:
    """Steps 3 and 4: an ended room says so, even for a file it holds."""
    assert refusal(decided(books, "R-3", B))[0] == "files.room-ended"


def test_a_file_the_room_has_wins_over_a_full_room(books: Books) -> None:
    """Steps 4 and 5: the same bytes under the same name are unchanged, even with no room left."""
    assert unchanged(decided(books, "R-1", A, settings=Settings(600, "F"))).startswith("R-1 has")


def test_the_same_bytes_under_another_name_are_a_new_record_and_cost_nothing(books: Books) -> None:
    """The danger: the same screenshot attached twice refused, or counted twice."""
    assert isinstance(decided(books, "R-1", replace(A, name="again.png"), settings=Settings(600,
                      "F")), Write)  # fmt: skip
    books.files.handle(record("R-1", replace(A, name="again.png")))
    assert books.files.book.usage("R-1") == 600


def test_the_quota_keeps_a_file_that_fills_it_and_refuses_one_byte_past(books: Books) -> None:
    assert isinstance(decided(books, "R-1", stored("c" * 400)), Write)
    assert refusal(decided(books, "R-1", stored("c" * 401)))[0] == "files.room-full"


def test_a_paused_room_takes_a_file(books: Books) -> None:
    """Pausing stops agents, not people sharing files."""
    assert isinstance(decided(books, "R-2", A), Write)


def test_check_fits_refuses_as_decide_would_before_any_byte(books: Books) -> None:
    """The danger: a pre-check that lets through what decide refuses, or refuses what fits."""
    rooms, files = books.rooms.book, books.files.book
    for room, size, code in (("R-9", 1, "rooms.not-found"), ("R-3", 1, "files.room-ended"),
                             ("R-1", 401, "files.room-full")):  # fmt: skip
        with pytest.raises((RoomError, FileRefused)) as caught:
            check_fits(rooms, files, room, size, QUOTA)
        assert caught.value.code == code
    check_fits(rooms, files, "R-1", 400, QUOTA)
    books.files.check_fits("R-2", 1000)


def test_check_fits_leaves_only_a_retry_of_a_seen_key_to_decide(books: Books) -> None:
    """The danger: a retry refused before decide's retry check can give its record back, as
    files.room-ended or files.room-full; or a seen key carrying another room's or another size's
    file past the room's status and quota, or answering for a room that isn't there."""
    rooms, files = books.rooms.book, books.files.book
    check_fits(rooms, files, "R-3", 100, QUOTA, upload_key("k3"))
    check_fits(rooms, files, "r-1", 600, QUOTA, upload_key("k1"))
    for room, size, key, code in (("R-9", 600, "k1", "rooms.not-found"),
                                  ("R-3", 101, "k3", "files.room-ended"),
                                  ("R-3", 600, "k1", "files.room-ended"),
                                  ("R-1", 601, "k1", "files.room-full"),
                                  ("R-3", 100, "unseen", "files.room-ended")):  # fmt: skip
        with pytest.raises((RoomError, FileRefused)) as caught:
            check_fits(rooms, files, room, size, QUOTA, upload_key(key))
        assert caught.value.code == code


def test_decide_is_pure(books: Books) -> None:
    """The same arguments give the same answer, and nothing is written or changed."""
    before, book = books.ledger.reader.last_seq(), books.files.book
    first, second = decided(books, "R-2", A), decided(books, "R-2", A)
    assert first == second
    assert (books.ledger.reader.last_seq(), books.files.book) == (before, book)


def uploaded(seq: int = 10, stream: str = "files:R-1", type_: str = "file.uploaded",
             key: str | None = None, **changes: object) -> StoredEvent:  # fmt: skip
    payload = {"room": "R-1", "sha256": A.sha256, "size": 600, "kind": "image",
               "media_type": "image/png", "name": "a.png", "via": "token"} | changes  # fmt: skip
    return StoredEvent(seq, 1, stream, type_, 1, "dana", payload, key)  # type: ignore[arg-type]


@pytest.mark.parametrize(("event", "problem"), [
    (uploaded(type_="file.deleted"), "file.deleted isn't a file event this Horkos knows"),
    (uploaded(room="R-9", stream="files:R-9"), "it's for R-9, a room that doesn't exist"),
    (uploaded(stream="files:R-2"), "its stream files:R-2 isn't R-1's"),
    (uploaded(key="files.upload:k1"), "its key made F-4 already"),
    (uploaded(sha256="../x"), "its sha256 isn't 64 lowercase hex digits"),
    (uploaded(size=0), "its size isn't a whole number of bytes from 1"),
    (uploaded(size=True), "its size isn't a whole number of bytes from 1"),
    (uploaded(size=601), "its size, 601, isn't 600, the size of those bytes"),
    (uploaded(kind="html"), "its kind, html, isn't image, pdf or text"),
    (uploaded(name=""), "its name isn't text"),
])  # fmt: skip
def test_an_impossible_history_is_refused_with_its_seq(
    books: Books, event: StoredEvent, problem: str
) -> None:
    """Horkos never guesses which files a room holds: the start stops at the event's seq."""
    assert books.files.book.in_room("R-1")[0].id == "F-4"
    with pytest.raises(ReplayError) as caught:
        evolve(books.files.book, event, books.rooms.book)
    assert (caught.value.code, caught.value.seq) == ("files.bad-history", 10)
    assert caught.value.what == f"The ledger's file history is impossible at event 10: {problem}."
    assert evolve(FileBook(), uploaded(), books.rooms.book).usage("R-1") == 600
