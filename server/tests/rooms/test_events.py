"""The room events' streams, keys and payloads, and ReplayError."""

from horkos.rooms.events import (
    FIRST_ROOM_KEY,
    TYPES,
    ReplayError,
    changed,
    create_key,
    created,
    renamed,
    stream_for,
)
from horkos.rooms.model import Status


def test_streams_keys_and_payloads_are_as_documented() -> None:
    """The ledger's room events are a contract with every later reader: their shape is fixed."""
    assert stream_for("R-4") == "room:R-4"
    assert (create_key("abc"), FIRST_ROOM_KEY) == ("rooms.create:abc", "rooms.first-room")
    assert created("R-4", 4, "Checkout", Status.ACTIVE, "token") == {
        "id": "R-4", "number": 4, "title": "Checkout", "status": "active", "via": "token"
    }  # fmt: skip
    assert renamed("New", "Old", "session:3fa2b1c9") == {
        "title": "New", "previous": "Old", "via": "session:3fa2b1c9"
    }  # fmt: skip
    assert changed(None, "token") == {"reason": None, "via": "token"}
    assert sorted(TYPES) == [
        "room.created", "room.ended", "room.paused", "room.renamed", "room.resumed"
    ]  # fmt: skip


def test_a_replay_error_names_the_seq_and_the_fix() -> None:
    """The server's refusal to start must say which event and what to do."""
    error = ReplayError(17, "it creates R-1 again")
    assert (error.seq, error.code) == (17, "rooms.bad-history")
    assert (
        error.what == "The ledger's room history is impossible at event 17: it creates R-1 again."
    )
    assert error.fix.startswith("run horkos ledger check")
