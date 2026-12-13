"""The client against a live room: it sends the token to the recorded address only, uses the
socket when there is one, and turns each failure into its message and fix."""

import shutil
import ssl
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from aiohttp import ClientTimeout

from horkos.access import TokenUnsafe, token_path
from horkos.client import ClientError, Located, RoomClient, connect, find_server
from horkos.client.locate import Address
from horkos.state import SERVER, Holder, StateLock
from tests.access.live import live_room
from tests.server.kit import self_signed

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="Unix sockets and modes")


def test_a_call_carries_the_token(tmp_path: Path) -> None:
    with live_room(tmp_path) as room:
        reply = connect(room.folder).call("GET", "/api/auth/session")
    assert (reply.status, reply.data) == (200, {"via": "token", "sessions": 0})


@POSIX_ONLY
def test_the_socket_is_used_when_there_is_one(tmp_path: Path) -> None:
    path = Path(tempfile.mkdtemp(prefix="hk", dir="/tmp")) / "room.sock"
    try:
        with live_room(tmp_path, socket=path) as room:
            client = connect(room.folder)
            assert client.located.address.socket == path
            assert client.call("GET", "/api/auth/session").data["via"] == "token"
    finally:
        path.unlink(missing_ok=True)
        path.parent.rmdir()


def test_no_token_is_read_or_sent_without_a_live_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A port the lock doesn't vouch for, maybe another user's, never sees the token."""
    read: list[Path] = []
    monkeypatch.setattr("horkos.client.read_token", read.append)
    with pytest.raises(ClientError, match="No server runs"):
        connect(tmp_path)
    assert read == []


@POSIX_ONLY
def test_an_unsafe_token_file_is_refused(tmp_path: Path) -> None:
    with live_room(tmp_path) as room:
        token_path(room.folder).chmod(0o640)
        with pytest.raises(TokenUnsafe):
            connect(room.folder)


def test_a_refused_token_says_the_server_restarted(tmp_path: Path) -> None:
    with live_room(tmp_path) as room:
        client = RoomClient(find_server(room.folder), "horkos_local_" + "A" * 43)
        with pytest.raises(ClientError) as caught:
            client.call("GET", "/api/auth/session")
    assert caught.value.code == "client.refused"
    assert "restarted while the command ran" in caught.value.what
    assert caught.value.fix == "run the command again."


def test_another_refusal_carries_the_servers_words(tmp_path: Path) -> None:
    with live_room(tmp_path) as room:
        with pytest.raises(ClientError) as caught:
            connect(room.folder).call("DELETE", "/api/auth/session")
        assert "horkos token rotate" in caught.value.what
        with pytest.raises(ClientError) as missing:
            connect(room.folder).call("GET", "/nowhere")
    assert caught.value.code == "request.bad"
    assert missing.value.code == "request.not-found"


def test_an_address_that_doesnt_answer_says_where_and_why(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER) as lock:
        lock.record(listening=("http://127.0.0.1:9",))  # The discard port: nothing listens.
        client = RoomClient(find_server(tmp_path), "horkos_local_x")
        with pytest.raises(ClientError) as caught:
            client.call("GET", "/api/auth/session")
    assert caught.value.code == "client.cant-connect"
    assert caught.value.what.startswith("Can't reach the server at http://127.0.0.1:9: ")
    assert "horkos token check" in caught.value.fix


def test_a_timeout_and_a_bad_answer_each_say_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with live_room(tmp_path) as room:
        client = connect(room.folder)
        monkeypatch.setattr("horkos.client.http.TIMEOUT", ClientTimeout(total=0.05))
        with pytest.raises(ClientError, match=r"didn't answer within 0\.05 seconds"):
            client.call("POST", "/test/slow?seconds=2")
        monkeypatch.undo()
        with pytest.raises(ClientError, match="wasn't the room's"):
            client.call("GET", "/test/bad-json")


def test_the_located_server_lists_its_web_addresses() -> None:
    holder = replace(Holder.now(SERVER), listening=("/run/x.sock", "http://127.0.0.1:1"))
    located = Located(Path(), holder, Address("http://127.0.0.1:1"))
    assert located.web_bases == ("http://127.0.0.1:1",)


@pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")
def test_over_tls_the_servers_own_certificate_is_the_one_trusted(tmp_path: Path) -> None:
    cert, key = self_signed(tmp_path)
    serving = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    serving.load_cert_chain(cert, key)
    with live_room(tmp_path, tls=serving) as room:
        assert room.url.startswith("https://127.0.0.1:")
        assert connect(room.folder, cert).call("GET", "/api/auth/session").status == 200
        with pytest.raises(ClientError, match="Can't reach the server"):
            connect(room.folder).call("GET", "/api/auth/session")  # No pin: refused.
