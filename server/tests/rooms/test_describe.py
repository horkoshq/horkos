"""How a room is shown: its JSON, the list's order, its ETag and its tone."""

from horkos.output import ToneName
from horkos.rooms.describe import STATUS_TONES, etag, ordered, room_json
from horkos.rooms.model import EMPTY, Room, Stamp, Status

OPENED = Stamp(1_797_256_931_204_000, "dana", "token")
PAUSED = Stamp(1_797_270_003_918_000, "dana", "session:3fa2b1c9",
               "Waiting on the payment provider's sandbox keys")  # fmt: skip


def room(number: int, status: Status, at: int) -> Room:
    stamp = Stamp(at, "dana", "token")
    return Room(f"R-{number}", number, f"Room {number}", status, stamp, stamp, number)


def test_a_room_as_json_is_the_documented_shape() -> None:
    """The API and --json promise this shape to every client, with times in UTC to the
    microsecond."""
    found = Room("R-4", 4, "Checkout redesign", Status.PAUSED, OPENED, PAUSED, 418)
    assert room_json(found) == {
        "id": "R-4",
        "number": 4,
        "title": "Checkout redesign",
        "status": "paused",
        "created": {"at": "2026-12-14T14:02:11.204000Z", "by": "dana", "via": "token",
                    "reason": None},
        "changed": {"at": "2026-12-14T17:40:03.918000Z", "by": "dana",
                    "via": "session:3fa2b1c9",
                    "reason": "Waiting on the payment provider's sandbox keys"},
        "revision": 418,
    }  # fmt: skip
    assert etag(found) == '"418"'


def test_the_list_is_by_status_then_latest_change() -> None:
    """Active first, then paused, then ended; within each, the latest change of status first,
    and the higher number first when two changed at once."""
    book = EMPTY
    for each in (
        room(1, Status.ENDED, 50),
        room(2, Status.PAUSED, 10),
        room(3, Status.ACTIVE, 5),
        room(4, Status.PAUSED, 20),
        room(5, Status.ACTIVE, 5),
        room(6, Status.ENDED, 60),
    ):
        book = book.with_room(each)
    assert [each.id for each in ordered(book)] == ["R-5", "R-3", "R-4", "R-2", "R-6", "R-1"]
    shown = ordered(book, (Status.PAUSED, Status.ACTIVE))
    assert [each.id for each in shown] == ["R-5", "R-3", "R-4", "R-2"]


def test_each_status_has_its_tone() -> None:
    """states.json has no room group, so the statuses map to tones in this one place."""
    assert STATUS_TONES == {
        Status.ACTIVE: ToneName.GO,
        Status.PAUSED: ToneName.NEUTRAL,
        Status.ENDED: ToneName.QUIET,
    }
