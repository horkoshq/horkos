"""The actions: each change of status's name, words and the status it leaves."""

from horkos.rooms.actions import CHANGES, Create, End, Pause, Resume
from horkos.rooms.events import TYPES
from horkos.rooms.model import Status


def test_each_change_has_its_name_words_and_status_after() -> None:
    """reason_required lists changes by name, and each verb names its event type."""
    assert {name: (kind.verb, kind.gerund, kind.after) for name, kind in CHANGES.items()} == {
        "pause": ("paused", "Pausing", Status.PAUSED),
        "resume": ("resumed", "Resuming", Status.ACTIVE),
        "end": ("ended", "Ending", Status.ENDED),
    }
    assert {f"room.{kind.verb}" for kind in (Pause, Resume, End)} <= TYPES
    assert Create(by="dana", via="token").status is Status.ACTIVE
    assert Create(by="dana", via="token", paused=True).status is Status.PAUSED
