"""decide's order of checks: for each pair of problems a request can have at once, the earlier
check wins, so a request with two problems always gets the same answer.

    1 text  2 the room exists  3 If-Match  4 allowed from status  5 already  6 limit  7 reason

Pairs that can't happen together have no test, each for the reason given:
- 1 and 7: text is refused only when it's given, and 7 is about a reason that wasn't.
- 2 and 4, 2 and 5: a room that doesn't exist has no status.
- 4 and 5: 4 refuses only pause and resume of an ended room, and 5 needs the room to be paused
  or active already; an ended room ended again passes 4.
"""

from pathlib import Path

import pytest

from horkos.rooms.actions import RoomAction
from tests.rooms import kit
from tests.rooms.books import decided, refusal, three_rooms, unchanged

BAD = "Bad\u202etext"
STALE = (999,)
FULL: dict[str, object] = {"max_active": 1}
"""R-1 is active, so one more active room is beyond it."""

# Each pair: the action, the settings, and the code the earlier check gives.
PAIRS: dict[str, tuple[RoomAction, dict[str, object], str]] = {
    "1 over 2": (kit.rename("R-9", BAD), {}, "rooms.bad-title"),
    "1 over 3": (kit.pause("R-1", reason=BAD, if_match=STALE), {}, "rooms.bad-reason"),
    "1 over 4": (kit.pause("R-3", reason=BAD), {}, "rooms.bad-reason"),
    "1 over 5": (kit.pause("R-2", reason=BAD), {}, "rooms.bad-reason"),
    "1 over 6": (kit.resume("R-2", reason=BAD), FULL, "rooms.bad-reason"),
    "2 over 3": (kit.pause("R-9", if_match=STALE), {}, "rooms.not-found"),
    "2 over 6": (kit.resume("9"), FULL, "rooms.not-found"),
    "2 over 7": (kit.end("R-9"), {}, "rooms.not-found"),
    "3 over 4": (kit.pause("R-3", if_match=STALE), {}, "rooms.changed"),
    "3 over 5": (kit.pause("R-2", if_match=STALE), {}, "rooms.changed"),
    "3 over 6": (kit.resume("R-2", if_match=STALE), FULL, "rooms.changed"),
    "3 over 7": (kit.end("R-1", if_match=STALE), {}, "rooms.changed"),
    "4 over 6": (kit.resume("R-3"), FULL, "rooms.ended"),
    "4 over 7": (kit.pause("R-3"), {"reason_required": ["pause"]}, "rooms.ended"),
    "6 over 7": (kit.resume("R-2"), FULL | {"reason_required": ["resume"]},
                 "rooms.too-many-active"),
}  # fmt: skip


@pytest.mark.parametrize(("action", "fields", "code"), PAIRS.values(), ids=list(PAIRS))
def test_the_earlier_check_wins(
    tmp_path: Path, action: RoomAction, fields: dict[str, object], code: str
) -> None:
    """The danger: the answer to a request with two problems depending on luck, so a client
    fixes one problem only to be told of another it was never shown first."""
    with three_rooms(tmp_path) as service:
        assert refusal(decided(service, action, **fields))[0] == code


def test_5_over_6_a_resumed_active_room_is_unchanged_at_the_limit(tmp_path: Path) -> None:
    """The danger: a harmless retried resume refused because the room itself fills the limit."""
    with three_rooms(tmp_path) as service:
        assert unchanged(decided(service, kit.resume("R-1"), **FULL)) == "R-1 is active already."


def test_5_over_7_ending_an_ended_room_needs_no_reason(tmp_path: Path) -> None:
    """The danger: a retried end refused for want of a reason it already recorded."""
    with three_rooms(tmp_path) as service:
        assert unchanged(decided(service, kit.end("R-3"))) == "R-3 has ended already."


def test_create_text_comes_before_the_retry_and_the_limit(tmp_path: Path) -> None:
    """The danger, for create, which runs 1, the retry check, then 6: a bad title answered as a
    retry or as a full room."""
    with three_rooms(tmp_path) as service:
        service.handle(kit.create(title="Search", paused=True, key="rooms.create:k"))
        bad = kit.create(title=BAD, paused=True, key="rooms.create:k")
        assert refusal(decided(service, bad))[0] == "rooms.bad-title"
        assert refusal(decided(service, kit.create(title=BAD)))[0] == "rooms.bad-title"


def test_create_retry_comes_before_the_limit(tmp_path: Path) -> None:
    """The danger: a retry of a create that went through refused because the room it opened
    now fills the limit, so the client thinks no room was made."""
    with kit.service_in(tmp_path) as service:
        first = service.handle(kit.create(title="Search", key="rooms.create:k")).room
        again = unchanged(decided(service, kit.create(title="Search", key="rooms.create:k")))
        assert again == f"{first.id} was opened by this request already."
