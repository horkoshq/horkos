"""The rooms' log records: the facts of each change, and never the words people typed. The ledger
keeps the words; the log keeps the facts."""

from pathlib import Path
from typing import cast

import pytest

from horkos.rooms import Pause, RoomChange, RoomError
from horkos.rooms.events import create_key
from tests.log_kit import Logs
from tests.rooms import kit

TITLE = "Quokka-Zephyr launch plan"
REASON = "Marmalade-Obsidian sandbox keys"
KEY = "KEY-Pelican-Turmeric-7731"
SESSION = "session:3fa2b1c9"


def test_each_change_is_logged_with_its_facts(tmp_path: Path, logs: Logs) -> None:
    """The danger: a change no one can find in the log, or one logged without who and how."""
    with kit.service_in(tmp_path, max_active=2) as service:
        service.handle(kit.create(title="Search"))
        service.handle(kit.rename("R-1", "Search ranking"))
        service.handle(Pause(by="dana", via=SESSION, room="R-1", reason="Keys"))
        service.handle(kit.resume("R-1"))
        service.handle(kit.end("R-1", reason="Done"))
    expected = {
        "rooms.created": ("Opened R-1, by dana.", "token", False),
        "rooms.renamed": ("Renamed R-1, by dana.", "token", False),
        "rooms.paused": ("Paused R-1, by dana.", SESSION, True),
        "rooms.resumed": ("Resumed R-1, by dana.", "token", False),
        "rooms.ended": ("Ended R-1, by dana.", "token", True),
    }
    for name, (message, via, has_reason) in expected.items():
        record = logs.one(name)
        assert (record["level"], record["message"]) == ("info", message)
        assert record["fields"] == {"room": "R-1", "by": "dana", "via": via,
                                    "has_reason": has_reason}  # fmt: skip


def test_no_record_holds_a_title_a_reason_or_a_key(tmp_path: Path, logs: Logs) -> None:
    """The danger: what people typed, or a retry key, copied into log files that are kept for
    weeks, shared in bug reports, and read by anyone debugging."""
    key = create_key(KEY)

    def broken(change: RoomChange) -> None:
        raise RuntimeError("the live view fell over")

    with kit.service_in(tmp_path, reason_required=["pause", "resume", "end"]) as service:
        service.subscribe(broken)
        service.handle(kit.create(title=TITLE, key=key))
        service.handle(kit.create(title=TITLE, key=key))  # A retry: unchanged.
        refusals = [
            kit.create(title=TITLE + " v2", key=key),  # The key reused.
            kit.create(title=TITLE),  # Too many active.
            kit.rename("R-1", TITLE + "\u202e"),  # A bidi control.
            kit.rename("R-9", TITLE),  # No such room.
            kit.pause("R-1", reason=REASON + "\x07"),  # A control character.
            kit.pause("R-1"),  # No reason.
            kit.rename("R-1", TITLE, if_match=(99,)),  # A stale view.
        ]
        for action in refusals:
            with pytest.raises(RoomError):
                service.handle(action)
        service.handle(kit.rename("R-1", TITLE + " v3"))
        service.handle(kit.pause("R-1", reason=REASON))
        service.handle(kit.resume("R-1", reason=REASON))
        service.handle(kit.end("R-1", reason=REASON))
        with pytest.raises(RoomError):
            service.handle(kit.resume("R-1", reason=REASON))  # Ended.
    assert len(logs.events("rooms.listener_failed")) == 5
    everything = logs.text + "\n".join(str(each) for each in logs.files())
    for word in ("Quokka", "Zephyr", "Marmalade", "Obsidian", "Pelican", "Turmeric"):
        assert word not in everything, word
    assert cast(dict[str, object], logs.one("rooms.created")["fields"])["room"] == "R-1"
