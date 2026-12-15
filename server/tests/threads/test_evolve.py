"""evolve: each thread event turns into the thread it records, and each impossible history is
refused with its seq. The danger is a book that guesses: a thread the ledger can't explain."""

from dataclasses import replace
from typing import Any

import pytest

from horkos.json_data import JsonData
from horkos.ledger import StoredEvent
from horkos.rooms import EMPTY as NO_ROOMS
from horkos.rooms import Room, RoomBook, Stamp, Status
from horkos.threads import EMPTY, ReplayError, ThreadStatus, evolve
from horkos.threads.model import Opened

STAMP = Stamp(1, "dana", "token")
ROOMS: RoomBook = NO_ROOMS.with_room(Room("R-1", 1, "Room 1", Status.ACTIVE, STAMP, STAMP, 1, 1))


def stored(seq: int, type_: str, thread: str = "api", **payload: JsonData) -> StoredEvent:
    base: dict[str, Any] = {"room": "R-1", "thread": thread, "via": "token"}
    stream = f"thread:R-1/{thread}"
    return StoredEvent(seq, seq * 10, stream, type_, 1, "dana", {**base, **payload})


def opened(seq: int = 2, thread: str = "api", **payload: JsonData) -> StoredEvent:
    fields: dict[str, JsonData] = {"title": "API", "tags": ["backend"]} | payload
    return stored(seq, "thread.opened", thread, **fields)


def test_opened_adds_an_open_thread_and_remembers_its_key() -> None:
    book = evolve(EMPTY, replace(opened(), key="threads.open:k"), ROOMS)
    thread = book.threads[("R-1", "api")]
    assert (thread.title, thread.status, thread.tags, thread.revision) == (
        "API", ThreadStatus.OPEN, ("backend",), 2)  # fmt: skip
    assert thread.created == thread.changed == Stamp(20, "dana", "token")
    assert book.keys == {"threads.open:k": Opened("R-1", "api", "API", ("backend",))}
    assert evolve(EMPTY, replace(opened(), key="other:k"), ROOMS).keys == {}


def test_each_change() -> None:
    book = evolve(EMPTY, opened(), ROOMS)
    book = evolve(book, stored(3, "thread.renamed", title="API v2", previous="API"), ROOMS)
    book = evolve(book, stored(4, "thread.tagged", tags=["release"], added=["release"],
                               removed=["backend"]), ROOMS)  # fmt: skip
    book = evolve(book, stored(5, "thread.completed", reason="Shipped"), ROOMS)
    thread = book.threads[("R-1", "api")]
    assert (thread.title, thread.tags, thread.status, thread.revision) == (
        "API v2", ("release",), ThreadStatus.COMPLETED, 5)  # fmt: skip
    assert thread.changed == Stamp(50, "dana", "token", "Shipped")
    book = evolve(book, stored(6, "thread.reopened", reason=None), ROOMS)
    assert book.threads[("R-1", "api")].status is ThreadStatus.OPEN


IMPOSSIBLE = [
    ("unknown type", [stored(2, "thread.archived")], "thread.archived isn't a thread event"),
    ("message", [stored(2, "message.posted", text="x")], "message.posted isn't a thread event"),
    ("unknown room", [replace(opened(), payload={**opened().payload, "room": "R-9"})],
     "it's for R-9, a room that doesn't exist"),
    ("wrong stream", [replace(opened(), stream="thread:R-1/other")],
     "its stream thread:R-1/other isn't R-1/api's"),
    ("opened twice", [opened(2), opened(3)], "it opens R-1/api again"),
    ("main opened", [opened(2, "main")], "it opens R-1/main, which is a rule, never an event"),
    ("unknown thread", [stored(2, "thread.renamed", title="x", previous="y")],
     "it changes R-1/api, a thread that doesn't exist"),
    ("main changed", [stored(2, "thread.completed", "main", reason=None)],
     "it changes R-1/main, a thread that doesn't exist"),
    ("reopen an open one", [opened(), stored(3, "thread.reopened", reason=None)],
     "it's thread.reopened, but R-1/api is open already"),
    ("complete twice", [opened(), stored(3, "thread.completed", reason=None),
                        stored(4, "thread.completed", reason=None)],
     "it's thread.completed, but R-1/api is completed already"),
    ("no-op retag", [opened(), stored(3, "thread.tagged", tags=["backend"], added=[],
                                      removed=[])], "its tags don't follow"),
    ("retag that doesn't add up", [opened(), stored(3, "thread.tagged", tags=["x"], added=["y"],
                                                     removed=["backend"])],
     "its tags don't follow"),
    ("added tag already there", [opened(), stored(3, "thread.tagged", tags=["backend", "x"],
                                                   added=["backend", "x"], removed=[])],
     "its tags don't follow"),
    ("no title", [opened(title="")], "its title isn't text"),
    ("no via", [replace(opened(), payload={"room": "R-1", "thread": "api", "title": "API",
                                           "tags": []})], "its via isn't text"),
    ("tags unsorted", [opened(tags=["b", "a"])], "its tags isn't a sorted list of distinct tags"),
    ("tags not text", [opened(tags=[1])], "its tags isn't a sorted list"),
    ("tags not a list", [opened(tags="backend")], "its tags isn't a sorted list"),
    ("rename with no previous", [opened(), stored(3, "thread.renamed", title="x")],
     "its previous isn't text"),
    ("empty reason", [opened(), stored(3, "thread.completed", reason="")],
     "its reason isn't text or null"),
]  # fmt: skip


@pytest.mark.parametrize(("name", "events", "problem"), IMPOSSIBLE, ids=[c[0] for c in IMPOSSIBLE])
def test_an_impossible_history_is_refused_with_its_seq(
    name: str, events: list[StoredEvent], problem: str
) -> None:
    book = EMPTY
    for event in events[:-1]:
        book = evolve(book, event, ROOMS)
    with pytest.raises(ReplayError) as refused:
        evolve(book, events[-1], ROOMS)
    assert refused.value.seq == events[-1].seq, name
    assert refused.value.code == "threads.bad-history"
    assert problem in refused.value.what
    assert refused.value.what.startswith(
        f"The ledger's thread history is impossible at event {events[-1].seq}: "
    )
    assert "Horkos never guesses a thread's state" in refused.value.fix


def test_evolve_changes_nothing_it_is_given() -> None:
    book = evolve(EMPTY, opened(), ROOMS)
    after = evolve(book, stored(3, "thread.completed", reason=None), ROOMS)
    assert book.threads[("R-1", "api")].status is ThreadStatus.OPEN
    assert after.threads[("R-1", "api")].status is ThreadStatus.COMPLETED
    assert EMPTY.threads == {}
