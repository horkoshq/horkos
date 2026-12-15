"""evolve: each room event's effect, and every impossible history refused with its seq."""

from typing import Any

import pytest

from horkos.ledger import StoredEvent
from horkos.rooms import EMPTY, ReplayError, RoomBook, Status, evolve
from horkos.rooms.model import Opened, Stamp

CREATE: dict[str, Any] = {
    "id": "R-1",
    "number": 1,
    "title": "Search",
    "status": "active",
    "via": "token",
}


def stored(seq: int, type_: str, stream: str = "room:R-1", actor: str = "dana",
           key: str | None = None, **payload: Any) -> StoredEvent:  # fmt: skip
    return StoredEvent(seq, 1_000 * seq, stream, type_, 1, actor, payload, key)


def history(*events: StoredEvent, book: RoomBook = EMPTY) -> RoomBook:
    for each in events:
        book = evolve(book, each)
    return book


OPENED = history(stored(1, "room.created", **CREATE))


def test_a_creation_makes_an_active_or_paused_room() -> None:
    """The room is what its first event says: id, number, title, status, who and when."""
    room = OPENED.rooms["R-1"]
    stamp = Stamp(1_000, "dana", "token")
    assert (room.id, room.number, room.title, room.status) == ("R-1", 1, "Search", Status.ACTIVE)
    assert (room.created, room.changed, room.revision) == (stamp, stamp, 1)
    paused = history(stored(1, "room.created", **(CREATE | {"status": "paused"})))
    assert paused.rooms["R-1"].status is Status.PAUSED
    assert dict(OPENED.numbers) == {1: "R-1"}


def test_each_change_of_status_stamps_who_how_and_why() -> None:
    """changed holds the last change of status, with its reason; revision is its seq."""
    book = history(
        stored(2, "room.paused", actor="lee", reason="Waiting", via="session:3fa2b1c9"),
        stored(3, "room.resumed", reason=None, via="token"),
        stored(4, "room.ended", reason="Done", via="token"),
        book=OPENED,
    )
    room = book.rooms["R-1"]
    assert (room.status, room.revision) == (Status.ENDED, 4)
    assert room.changed == Stamp(4_000, "dana", "token", "Done")
    paused = evolve(OPENED, stored(2, "room.paused", actor="lee", reason="W", via="session:ab"))
    assert paused.rooms["R-1"].changed == Stamp(2_000, "lee", "session:ab", "W")


def test_a_rename_changes_the_title_and_revision_only() -> None:
    """A rename isn't a change of status: `changed` stays, and an ended room can be renamed."""
    ended = evolve(OPENED, stored(2, "room.ended", reason="Done", via="token"))
    renamed = evolve(ended, stored(3, "room.renamed", title="Search v2", previous="Search",
                                   via="token"))  # fmt: skip
    room = renamed.rooms["R-1"]
    assert (room.title, room.revision, room.status) == ("Search v2", 3, Status.ENDED)
    assert room.changed == ended.rooms["R-1"].changed


@pytest.mark.parametrize("key", ["rooms.first-room", "rooms.create:abc"])
def test_a_creation_key_is_remembered_for_retries(key: str) -> None:
    """A retried request is matched by its key, even after a restart."""
    book = history(stored(1, "room.created", key=key, **CREATE))
    assert dict(book.keys) == {key: Opened("R-1", "Search", Status.ACTIVE)}


def test_another_key_is_no_creation_key() -> None:
    """Only the rooms' own keys stand for a creation request."""
    assert dict(history(stored(1, "room.created", key="other:1", **CREATE)).keys) == {}


@pytest.mark.parametrize(
    ("event", "problem"),
    [
        (stored(2, "room.archived", via="token"), "room.archived isn't a room event this Horkos"),
        (stored(2, "ask.created", via="token"), "ask.created isn't a room event"),
        (stored(2, "room.paused", stream="room:R-9", reason=None, via="t"), "room:R-9, a room"),
        (stored(2, "room.paused", stream="unit:R-1", reason=None, via="t"), "unit:R-1, a room"),
        (stored(2, "room.created", **CREATE), "it creates R-1 again"),
        (stored(2, "room.created", stream="room:S-1", **(CREATE | {"id": "S-1"})), "S-1 again"),
        (stored(2, "room.renamed", previous="Search", via="t"), "its title isn't text"),
        (stored(2, "room.renamed", title="", previous="Search", via="t"), "its title isn't"),
        (stored(2, "room.renamed", title="New", via="t"), "its previous isn't text"),
        (stored(2, "room.paused", reason=7, via="t"), "its reason isn't text or null"),
        (stored(2, "room.paused", reason="", via="t"), "its reason isn't text or null"),
        (stored(2, "room.paused", reason=None, via=None), "its via isn't text"),
    ],
)
def test_an_impossible_event_is_refused_with_its_seq(event: StoredEvent, problem: str) -> None:
    """Horkos never guesses a room's state: each of these stops the rebuild, naming the seq."""
    with pytest.raises(ReplayError) as refused:
        evolve(OPENED, event)
    assert refused.value.seq == 2
    assert problem in refused.value.problem


@pytest.mark.parametrize("type_", ["room.paused", "room.resumed", "room.ended"])
def test_an_ended_room_takes_no_change_of_status(type_: str) -> None:
    """An ended room is finished for good: a later pause, resume or end can't have happened."""
    ended = evolve(OPENED, stored(2, "room.ended", reason=None, via="token"))
    with pytest.raises(ReplayError, match=r"at event 3: it's .* but R-1 has ended"):
        evolve(ended, stored(3, type_, reason=None, via="token"))


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"title": None}, "its title isn't text"),
        ({"id": 1}, "its id isn't text"),
        ({"number": "1"}, "its number isn't a whole number from 1"),
        ({"number": True}, "its number isn't a whole number from 1"),
        ({"number": 0}, "its number isn't a whole number from 1"),
        ({"status": "ended"}, "its status isn't active or paused"),
        ({"status": 1}, "its status isn't active or paused"),
        ({"id": "R-2"}, "its id R-2 doesn't match its stream and number"),
        ({"number": 2}, "its id R-1 doesn't match its stream and number"),
    ],
)
def test_a_creation_that_isnt_one_is_refused(change: dict[str, Any], problem: str) -> None:
    """A room.created whose payload breaks its shape can't be turned into a room."""
    with pytest.raises(ReplayError) as refused:
        evolve(EMPTY, stored(5, "room.created", **(CREATE | change)))
    assert (refused.value.seq, refused.value.problem) == (5, problem)
