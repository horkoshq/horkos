"""locate.py: the CLI finds a live server through its lock, and its exact address, before any
token leaves the machine's memory."""

import socket
from dataclasses import replace
from pathlib import Path

import pytest

from horkos.client import ClientError, find_server
from horkos.client.locate import loopback_url, pick
from horkos.state import SERVER, StateLock


def test_no_lock_means_no_server(tmp_path: Path) -> None:
    """server.json alone, as a crash leaves it, is never believed."""
    (tmp_path / "server.json").write_text('{"purpose": "server"}', encoding="utf-8")
    with pytest.raises(ClientError) as caught:
        find_server(tmp_path)
    assert caught.value.what == "No server runs for this project."
    assert (caught.value.fix, caught.value.code) == ("start one with horkos serve.",
                                                     "client.no-server")  # fmt: skip


def test_a_command_holding_the_folder_is_no_server(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, "ledger migrate"), pytest.raises(ClientError) as caught:
        find_server(tmp_path)
    assert "horkos ledger migrate holds its state folder" in caught.value.what


def test_a_server_on_another_host_is_no_server(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER) as lock:
        lock.holder = replace(lock.holder, host="acme-elsewhere")
        lock.record(listening=("http://127.0.0.1:8787",))
        with pytest.raises(ClientError, match="runs on acme-elsewhere"):
            find_server(tmp_path)


def test_a_server_not_listening_yet_says_wait(tmp_path: Path) -> None:
    with StateLock.acquire(tmp_path, SERVER), pytest.raises(ClientError) as caught:
        find_server(tmp_path)
    assert caught.value.what == "The server is still starting: it isn't listening yet."


def test_the_address_is_exactly_what_server_json_records(tmp_path: Path) -> None:
    """Never a name resolved here: localhost could be ::1, where another user may listen."""
    with StateLock.acquire(tmp_path, SERVER) as lock:
        lock.record(listening=("http://127.0.0.1:41234",))
        found = find_server(tmp_path)
    assert (found.address.url, found.address.socket) == ("http://127.0.0.1:41234", None)
    assert found.holder.host == socket.gethostname()


@pytest.mark.parametrize(
    ("listening", "url"),
    [(("http://localhost:8787",), None), (("http://evil.example:80",), None),
     (("http://10.0.0.5:8787",), None), (("http://[::1]:8787/",), "http://[::1]:8787"),
     (("http://localhost:1", "https://127.0.0.1:9"), "https://127.0.0.1:9"), ((), None)],
)  # fmt: skip
def test_only_a_loopback_ip_address_is_used(listening: tuple[str, ...], url: str | None) -> None:
    found = pick(listening, platform="linux")
    assert (found.url if found else None) == url


def test_the_socket_is_preferred_off_windows() -> None:
    both = ("/run/room.sock", "http://127.0.0.1:8787")
    on_linux, on_windows = pick(both, platform="linux"), pick(both, platform="win32")
    assert on_linux is not None
    assert on_linux.socket == Path("/run/room.sock")
    assert on_linux.url == "http://localhost"  # The Host the server takes on its socket.
    assert on_windows is not None
    assert on_windows.url == "http://127.0.0.1:8787"
    assert not loopback_url("not a url")
