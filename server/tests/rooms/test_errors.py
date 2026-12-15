"""Each kind of refusal: its code, status and words, and that none holds a title."""

import pytest

from horkos.rooms import errors
from horkos.rooms.model import Room, Stamp, Status

TITLE = "Secret launch plan"
ROOM = Room("R-4", 4, TITLE, Status.PAUSED, Stamp(1, "dana", "token"), Stamp(1, "dana", "token"), 9)


@pytest.mark.parametrize(
    ("error", "code", "status"),
    [
        (errors.not_found("R-9"), "rooms.not-found", 404),
        (errors.ended(ROOM, "paused"), "rooms.ended", 409),
        (errors.too_many_active([ROOM], 1, "resume R-5"), "rooms.too-many-active", 409),
        (errors.changed(ROOM), "rooms.changed", 412),
        (errors.key_reused("R-4"), "rooms.key-reused", 409),
        (errors.bad_text("The title is empty.", "give one.", "title"), "rooms.bad-title", 422),
        (errors.bad_text("The reason is empty.", "give one.", "reason"), "rooms.bad-reason", 422),
        (errors.reason_required(ROOM, "end", "Ending"), "rooms.reason-required", 422),
    ],
)
def test_each_refusal_has_its_code_and_status_and_no_title(
    error: errors.RoomError, code: str, status: int
) -> None:
    """A refusal is logged and printed as it is, so it never holds the room's title."""
    assert (error.code, error.status) == (code, status)
    assert error.what.endswith(".")
    assert error.fix.endswith(".")
    assert TITLE not in error.what + error.fix + repr(error.extra)


def test_the_messages_say_what_and_what_next() -> None:
    """The words a person sees for the common refusals, exactly."""
    many = errors.too_many_active([ROOM, ROOM], 2, "open an active room")
    assert many.what == (
        "Can't open an active room: 2 rooms are active already (R-4, R-4), and rooms.max_active "
        "allows 2."
    )
    assert many.extra == {"active": ["R-4", "R-4"], "max_active": 2}
    assert errors.changed(ROOM).extra == {"revision": 9}
    assert errors.ended(ROOM, "resumed").what == "R-4 has ended, so it can't be resumed."
    assert errors.reason_required(ROOM, "end", "Ending").what == (
        "Ending R-4 needs a reason: rooms.reason_required lists end."
    )
    assert errors.not_found("r-9").fix == (
        "use a room's id or its number: horkos rooms --all lists every room."
    )


@pytest.mark.parametrize("reference", ["x" * 41, "R-1\n", "\u202eR-1"])
def test_a_reference_that_cant_be_shown_isnt_echoed(reference: str) -> None:
    """A long or unprintable reference would put a stranger's text in the answer."""
    assert errors.not_found(reference).what == "There's no room with that name."


def test_refusals_compare_as_values() -> None:
    """decide is pure: the same refusal twice must be equal, and hash alike."""
    assert errors.changed(ROOM) == errors.changed(ROOM)
    assert hash(errors.changed(ROOM)) == hash(errors.changed(ROOM))
    assert errors.changed(ROOM) != errors.key_reused("R-4")
    assert errors.changed(ROOM) != "rooms.changed"
