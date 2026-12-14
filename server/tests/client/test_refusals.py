"""The client's headers and refusals: what a command needs to act on the room's answer."""

from pathlib import Path

import pytest

from horkos.client import ClientError, connect
from tests.access.live import live_room


def test_headers_reach_the_server(tmp_path: Path) -> None:
    """An Idempotency-Key that never left the CLI would let a retried create open two rooms."""
    key = {"Idempotency-Key": "retry-me"}
    with live_room(tmp_path) as room:
        client = connect(room.folder)
        first = client.call("POST", "/api/rooms", {"paused": True}, key)
        again = client.call("POST", "/api/rooms", {"paused": True}, key)
    assert (first.status, again.status) == (201, 200)
    assert first.data["room"]["id"] == again.data["room"]["id"] == "R-1"


def test_a_refusal_carries_its_fix_and_status(tmp_path: Path) -> None:
    """The CLI shows the room's own fix, not a generic one, and picks its exit code by status."""
    with live_room(tmp_path) as room, pytest.raises(ClientError) as caught:
        connect(room.folder).call("GET", "/api/rooms/R-9")
    assert caught.value.code == "rooms.not-found"
    assert caught.value.status == 404
    assert caught.value.what == "There's no room R-9."
    assert "horkos rooms --all" in caught.value.fix


def test_a_problem_without_a_fix_keeps_the_generic_one(tmp_path: Path) -> None:
    """Routes that give no fix still get one: no error reaches a person without a next step."""
    with live_room(tmp_path) as room, pytest.raises(ClientError) as caught:
        connect(room.folder).call("GET", "/nowhere")
    assert (caught.value.status, caught.value.code) == (404, "request.not-found")
    assert caught.value.fix == "run horkos token check, then try again."


def test_a_connection_failure_has_no_status() -> None:
    """Only an answer from the server has a status: a failure to connect is 0."""
    assert ClientError("Can't reach it.", "start it.").status == 0
