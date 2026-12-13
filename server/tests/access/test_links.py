"""links.py: the sign-in link's base, and when a browser is opened."""

import webbrowser
from pathlib import Path

import pytest

from horkos.access.links import open_browser, sign_in_base
from horkos.client import ClientError, Located
from horkos.client.locate import Address
from horkos.state import SERVER, Holder

ALLOWED = ("room.example.org", "other.example:8443")


def located(*listening: str) -> Located:
    holder = Holder.now(SERVER)
    holder = Holder(holder.purpose, holder.pid, holder.started, holder.version, holder.host,
                    listening)  # fmt: skip
    return Located(Path(), holder, Address("http://127.0.0.1:8787"))


@pytest.mark.parametrize(
    ("given", "base"),
    [(None, "http://127.0.0.1:8787"), ("http://localhost:8787", "http://localhost:8787"),
     ("http://[::1]:8787/", "http://[::1]:8787"), ("https://room.example.org", "https://room.example.org"),
     ("https://ROOM.example.org:444", "https://ROOM.example.org:444"),
     ("https://other.example:8443", "https://other.example:8443")],
)  # fmt: skip
def test_the_servers_names_and_allowed_hosts_pass(given: str | None, base: str) -> None:
    assert sign_in_base(located("http://127.0.0.1:8787"), given, ALLOWED) == base


@pytest.mark.parametrize(
    ("given", "why"),
    [("https://evil.example", "isn't one of the server's names"),
     ("http://localhost:9999", "isn't one of the server's names"),
     ("https://other.example", "isn't one of the server's names"),
     ("ftp://room.example.org", "isn't an http or https address"),
     ("room.example.org", "isn't an http or https address"),
     ("https://user:pw@room.example.org", "with no path or query"),
     ("https://room.example.org/path", "with no path or query"),
     ("https://room.example.org/?x=1", "with no path or query")],
)  # fmt: skip
def test_any_other_address_is_refused(given: str, why: str) -> None:
    """A link for an address the room doesn't answer would send a live code somewhere else."""
    with pytest.raises(ClientError, match=why) as caught:
        sign_in_base(located("http://127.0.0.1:8787"), given, ALLOWED)
    assert caught.value.code == "client.bad-url"


def test_a_socket_only_server_needs_url() -> None:
    with pytest.raises(ClientError, match="Unix socket only"):
        sign_in_base(located("/run/room.sock"), None, ALLOWED)
    assert sign_in_base(located("/run/room.sock"), "https://room.example.org", ALLOWED)


def test_no_display_on_linux_means_no_browser() -> None:
    """Over SSH, webbrowser would start a text browser in this terminal: print the link instead."""
    launched: list[str] = []

    def launch(link: str) -> bool:
        launched.append(link)
        return True

    assert not open_browser("x", environ={}, platform="linux", launch=launch)
    assert launched == []
    assert open_browser("x", environ={"WAYLAND_DISPLAY": "w"}, platform="linux", launch=launch)
    assert open_browser("x", environ={}, platform="darwin", launch=launch)
    assert open_browser("x", environ={}, platform="win32", launch=launch)
    assert launched == ["x", "x", "x"]


def test_a_browser_that_fails_to_start_means_no_browser() -> None:
    def broken(link: str) -> bool:
        raise webbrowser.Error("none")

    assert not open_browser("x", environ={"DISPLAY": ":0"}, platform="linux", launch=broken)
    assert not open_browser("x", environ={"DISPLAY": ":0"}, platform="linux",
                            launch=lambda link: False)  # fmt: skip
