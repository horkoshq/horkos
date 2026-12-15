"""Finding the live server and its exact address, before the token goes anywhere.

1. The state folder's lock must be held by a live server: running_server() asks the OS lock, never
   server.json alone, which a crashed server leaves behind. No lock, no request, no token sent.
2. The address is exactly one that server.json's `listening` records, as the server holding the
   lock wrote it: never a name resolved here. If the server listens on 127.0.0.1:8787, the CLI
   connects there, not to localhost, which could resolve to ::1, where another user's program
   might listen. A Unix socket is preferred when there is one; a URL must name a loopback IP
   address, as the server's listeners record them.
"""

import ipaddress
import socket
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from horkos.access import AccessError
from horkos.state import SERVER, Holder, running_server

NO_SERVER = "No server runs for this project."
START = "start one with horkos serve."


class ClientError(AccessError):
    """The CLI can't reach or use the room, or the room refused: what, the fix, the code
    (client.*, or the problem detail's), and the HTTP status of a refusal, 0 when there's none."""

    code = "client.cant-connect"

    def __init__(
        self, what: str, fix: str = "", *, code: str | None = None, status: int = 0
    ) -> None:
        super().__init__(what, fix, code=code)
        self.status = status


@dataclass(frozen=True, slots=True)
class Address:
    """Where to connect: a loopback URL, or a Unix socket with the URL its requests carry."""

    url: str
    """The base URL of requests: http://127.0.0.1:8787, or http://localhost on the socket."""
    socket: Path | None = None
    shown: str = ""
    """As server.json records it, for messages."""


@dataclass(frozen=True, slots=True)
class Located:
    """The live server on a state folder: who holds it, and where to reach it."""

    folder: Path
    holder: Holder
    address: Address

    @property
    def web_bases(self) -> tuple[str, ...]:
        """Each http or https URL the server listens on, for a browser."""
        return tuple(each for each in self.holder.listening if is_url(each))


def is_url(entry: str) -> bool:
    return entry.startswith(("http://", "https://"))


def loopback_url(entry: str) -> bool:
    """Whether `entry` is an http or https URL whose host is a loopback IP address."""
    try:
        host = urlsplit(entry).hostname or ""
        return is_url(entry) and ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def pick(listening: tuple[str, ...], platform: str = sys.platform) -> Address | None:
    """The address to use: the socket when there is one, off Windows, else the first loopback
    URL. None when the server records nowhere it listens yet."""
    for entry in listening:
        if not is_url(entry) and platform != "win32":
            return Address("http://localhost", Path(entry), entry)
    for entry in listening:
        if loopback_url(entry):
            return Address(entry.rstrip("/"), None, entry)
    return None


def find_server(folder: Path) -> Located:
    """The live server on `folder`, or ClientError with its fix."""
    holder = running_server(folder)
    if holder is None:
        raise ClientError(NO_SERVER, START, code="client.no-server")
    if holder.purpose != SERVER:
        raise ClientError(f"{NO_SERVER} The command horkos {holder.purpose} holds its state "
                          "folder.", "wait for it to finish, then " + START,
                          code="client.no-server")  # fmt: skip
    if holder.host != socket.gethostname():
        where = f"The server runs on {holder.host}, not on this machine."
        raise ClientError(where, f"run the command on {holder.host}.", code="client.no-server")
    address = pick(holder.listening)
    if address is None:
        raise ClientError("The server is still starting: it isn't listening yet.",
                          "wait a moment, then run the command again.",
                          code="client.no-server")  # fmt: skip
    return Located(folder, holder, address)
