"""decide: every action from every status, the active limit, and every reason_required, each with
its exact words. The rooms: R-1 active, R-2 paused, R-3 ended (tests/rooms/books.py)."""

from itertools import combinations
from pathlib import Path

import pytest

from horkos.rooms import Write
from horkos.rooms.actions import RoomAction
from horkos.rooms.decide import Opening
from tests.rooms import kit
from tests.rooms.books import decided, refusal, three_rooms, unchanged, written_type

ALL = ("pause", "resume", "end")
SUBSETS = [list(each) for size in range(4) for each in combinations(ALL, size)]
BUILD = {"pause": kit.pause, "resume": kit.resume, "end": kit.end}
MOVING = {"pause": "R-1", "resume": "R-2", "end": "R-1"}
"""A room each change would move: pause and end an active room, resume a paused one."""

# The actions table, cell by cell: the action, the room (its status), and what decide gives.
WRITES = [
    (kit.rename("R-1", "New name"), "room.renamed"),
    (kit.rename("R-2", "New name"), "room.renamed"),
    (kit.rename("R-3", "New name"), "room.renamed"),
    (kit.pause("R-1"), "room.paused"),
    (kit.end("R-1", reason="Done"), "room.ended"),
    (kit.end("R-2", reason="Done"), "room.ended"),
]
UNCHANGED = [
    (kit.pause("R-2"), "R-2 is paused already."),
    (kit.resume("R-1"), "R-1 is active already."),
    (kit.end("R-3", reason="Done"), "R-3 has ended already."),
    (kit.rename("R-1", " Room   1 "), "R-1 has that title already."),
]
ENDED = [
    (kit.pause("R-3"), "R-3 has ended, so it can't be paused."),
    (kit.resume("R-3"), "R-3 has ended, so it can't be resumed."),
]


@pytest.mark.parametrize(("action", "kind"), WRITES)
def test_each_change_that_moves_a_room_is_written(
    tmp_path: Path, action: RoomAction, kind: str
) -> None:
    """The danger: an allowed change refused or dropped. Renames work from every status, even
    ended, so the record can carry a better name."""
    with three_rooms(tmp_path) as service:
        assert written_type(decided(service, action)) == kind


def test_resume_from_paused_is_written_under_the_limit(tmp_path: Path) -> None:
    """The danger: a paused room that can never come back."""
    with three_rooms(tmp_path) as service:
        assert written_type(decided(service, kit.resume("R-2"), max_active=2)) == "room.resumed"


@pytest.mark.parametrize(("action", "message"), UNCHANGED)
def test_a_room_in_that_state_already_is_unchanged(
    tmp_path: Path, action: RoomAction, message: str
) -> None:
    """The danger: a retried pause written twice, or a silent no-op: it says so instead. A
    rename to the same title after cleaning is unchanged too."""
    with three_rooms(tmp_path) as service:
        assert unchanged(decided(service, action)) == message


@pytest.mark.parametrize(("action", "message"), ENDED)
def test_an_ended_room_is_never_paused_or_resumed(
    tmp_path: Path, action: RoomAction, message: str
) -> None:
    """The danger: reopening an ended room, which the ledger keeps for the record."""
    with three_rooms(tmp_path) as service:
        assert refusal(decided(service, action)) == ("rooms.ended", 409, message)


def test_create_opens_an_active_room_or_a_paused_one(tmp_path: Path) -> None:
    """The danger: a create that ignores paused, or opens a room in any other status."""
    with kit.service_in(tmp_path) as service:
        for paused in (False, True):
            found = decided(service, kit.create(title="Search", paused=paused))
            assert isinstance(found, Write)
            assert isinstance(found.event, Opening)
            event = found.event.event(4)
            assert event.payload["status"] == ("paused" if paused else "active")
            assert (event.payload["id"], event.stream, event.type) == ("R-4", "room:R-4",
                                                                        "room.created")  # fmt: skip


def test_create_beyond_max_active_names_the_active_rooms(tmp_path: Path) -> None:
    """The danger: more active rooms than seats, rate limits and cost allow (from P1.8)."""
    with three_rooms(tmp_path) as service:
        assert refusal(decided(service, kit.create())) == ("rooms.too-many-active", 409,
            "Can't open an active room: 1 room is active already (R-1), and rooms.max_active "
            "allows 1.")  # fmt: skip
        assert isinstance(decided(service, kit.create(paused=True)), Write)
        service.handle(kit.create(paused=True))
        service.settings = kit.settings(max_active=2)
        service.handle(kit.resume("R-4"))
        found = refusal(decided(service, kit.create(), max_active=2))[2]
        assert found == (
            "Can't open an active room: 2 rooms are active already (R-1, R-4), "
            "and rooms.max_active allows 2."
        )


def test_resume_beyond_max_active_is_refused(tmp_path: Path) -> None:
    """The danger: resuming past the limit, which a create can't do either."""
    with three_rooms(tmp_path) as service:
        found = refusal(decided(service, kit.resume("R-2")))
        assert found == ("rooms.too-many-active", 409, "Can't resume R-2: 1 room is active "
                         "already (R-1), and rooms.max_active allows 1.")  # fmt: skip


@pytest.mark.parametrize("required", SUBSETS, ids=lambda each: "+".join(each) or "none")
@pytest.mark.parametrize("kind", ALL)
def test_every_combination_of_reason_required(
    tmp_path: Path, required: list[str], kind: str
) -> None:
    """The danger: a change that must be explained recorded without a reason, or one that
    needn't be refused. A reason is always allowed."""
    with three_rooms(tmp_path) as service:
        room = MOVING[kind]
        bare = decided(service, BUILD[kind](room), reason_required=required, max_active=2)
        given = decided(service, BUILD[kind](room, reason="Because"), reason_required=required,
                        max_active=2)  # fmt: skip
        assert isinstance(given, Write)
        if kind not in required:
            assert isinstance(bare, Write)
            return
        gerund = {"pause": "Pausing", "resume": "Resuming", "end": "Ending"}[kind]
        assert refusal(bare) == ("rooms.reason-required", 422,
                                 f"{gerund} {room} needs a reason: rooms.reason_required lists "
                                 f"{kind}.")  # fmt: skip
