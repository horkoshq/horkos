"""Who did something, in words: by and via once when they're the same, as for what horkos does
itself. Rooms and threads both show stamps this way."""

from horkos.rooms import Stamp
from horkos.rooms.commands import by_words, stamp_words
from horkos.rooms.show import history_item


def test_by_and_via_are_shown_once_when_they_are_the_same() -> None:
    """The first room is opened by horkos via horkos: "by horkos (horkos)" said it twice."""
    assert by_words("horkos", "horkos") == "by horkos"
    assert by_words("dana", "token") == "by dana (token)"
    assert stamp_words(Stamp(1_796_893_200_000_000, "horkos", "horkos")).endswith(", by horkos")


def test_a_history_entry_by_horkos_says_it_once() -> None:
    entry = {"seq": 1, "at": "2026-12-10T09:00:00.000000Z", "type": "room.created",
             "by": "horkos", "via": "horkos", "reason": None}  # fmt: skip
    assert history_item(entry).title == "by horkos"  # type: ignore[arg-type]
