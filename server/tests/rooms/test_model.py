"""RoomBook: finding a room by reference, counting by status, and never changing in place."""

import pytest

from horkos.rooms.model import ALREADY, EMPTY, Opened, Room, RoomBook, Stamp, Status

STAMP = Stamp(1_000, "dana", "token")


def room(room_id: str, number: int, status: Status = Status.ACTIVE, at: int = 1_000) -> Room:
    stamp = Stamp(at, "dana", "token")
    return Room(room_id, number, f"Room {number}", status, stamp, stamp, number)


def book(*rooms: Room) -> RoomBook:
    found = EMPTY
    for each in rooms:
        found = found.with_room(each)
    return found


BOOK = book(room("R-1", 1), room("R-3", 3, Status.PAUSED), room("ROOM-12", 12, Status.ENDED))


@pytest.mark.parametrize(
    ("reference", "found"),
    [("R-3", "R-3"), ("r-3", "R-3"), ("3", "R-3"), ("room-12", "ROOM-12"), ("12", "ROOM-12")],
)
def test_a_room_is_found_by_id_any_case_or_number(reference: str, found: str) -> None:
    """Every documented form names its room, old prefixes included after a prefix change."""
    assert (match := BOOK.find(reference)) is not None
    assert match.id == found


@pytest.mark.parametrize(
    "reference",
    ["R-2", "2", "03", "+3", " 3", "R3", "R-03", "", "1" * 20, "٣", "Room 1", "R-3 "],
)
def test_anything_else_finds_nothing(reference: str) -> None:
    """No fuzzy match: a leading zero, an Arabic digit, a title or a 20-digit number is no
    reference, so a typo can't act on the wrong room."""
    assert BOOK.find(reference) is None


def test_a_number_beyond_the_largest_finds_nothing_without_failing() -> None:
    """A reference of thousands of digits must not hit Python's limit on int()."""
    assert BOOK.find("9" * 5000) is None


def test_counts_and_status_lists() -> None:
    """The counts the list and the API give, by status, in order."""
    assert BOOK.counts() == {"active": 1, "paused": 1, "ended": 1}
    assert EMPTY.counts() == {"active": 0, "paused": 0, "ended": 0}
    assert [each.id for each in BOOK.with_status(Status.PAUSED)] == ["R-3"]
    assert (BOOK.last_number, EMPTY.last_number) == (12, 0)


def test_a_book_never_changes_in_place() -> None:
    """A reader holding a book must keep seeing it as it was while the writer moves on."""
    before = book(room("R-1", 1))
    after = before.with_room(room("R-1", 1, Status.PAUSED)).with_key(
        "rooms.first-room", Opened("R-1", "Room 1", Status.ACTIVE)
    )
    assert before.rooms["R-1"].status is Status.ACTIVE
    assert after.rooms["R-1"].status is Status.PAUSED
    assert (dict(before.keys), list(after.keys)) == ({}, ["rooms.first-room"])
    with pytest.raises(TypeError):
        before.rooms["R-2"] = room("R-2", 2)  # type: ignore[index]


def test_books_with_the_same_rooms_are_equal() -> None:
    """A rebuild from the ledger must compare equal to the live book."""
    assert book(room("R-1", 1), room("R-2", 2)) == book(room("R-1", 1)).with_room(room("R-2", 2))
    assert book(room("R-1", 1)) != book(room("R-1", 1, Status.PAUSED))
    assert RoomBook() == EMPTY


def test_the_unchanged_words_name_the_room() -> None:
    """Each status says plainly that nothing changed."""
    assert [ALREADY[each].format("R-3") for each in Status] == [
        "R-3 is active already.",
        "R-3 is paused already.",
        "R-3 has ended already.",
    ]
