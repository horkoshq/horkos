"""RoomClient: requests to the room over TCP or the Unix socket, with the token and short timeouts.

The token goes in `Authorization: Bearer` on every request, and only to the address locate.py
found, so never to a port the lock doesn't vouch for. Requests follow no redirect, use no proxy
from the environment (trust_env off) and keep no cookies, so the token can't be sent on anywhere.
A connection that fails becomes the address and the reason; a timeout says how long it waited; a
401 says the server refused the CLI's token, usually because it restarted while the command ran.
Any other error status carries the problem detail's own words, and its fix when it has one.
Over TLS, the server's own certificate from server.tls.cert is the only one trusted, when the
command has the config. Sources, checked 13 Dec 2026:
https://docs.aiohttp.org/en/stable/client_reference.html and
https://docs.aiohttp.org/en/stable/client_advanced.html#unix-domain-sockets
"""

import asyncio
import ssl
from dataclasses import dataclass, field
from typing import Any, cast

from aiohttp import (
    ClientConnectionError,
    ClientSession,
    ClientTimeout,
    DummyCookieJar,
    TCPConnector,
    UnixConnector,
)

from horkos.client.locate import ClientError, Located
from horkos.errors import CATALOGUE

TIMEOUT = ClientTimeout(total=10, connect=3)
"""The room answers on this machine: a request that takes longer than this won't come."""
REFUSED = ("The server refused the CLI's token. The server makes a new one at each start, so "
           "this is usually a server that restarted while the command ran.")  # fmt: skip


@dataclass(frozen=True, slots=True)
class Reply:
    """A response: its status and its JSON body, empty when it has none."""

    status: int
    data: dict[str, Any] = field(default_factory=dict[str, Any])


class RoomClient:
    """Calls the room server `located` found, with `token`."""

    def __init__(self, located: Located, token: str, tls: ssl.SSLContext | None = None) -> None:
        self.located, self._token, self._tls = located, token, tls

    def call(self, method: str, path: str, body: dict[str, Any] | None = None,
             headers: dict[str, str] | None = None) -> Reply:  # fmt: skip
        """`method` `path` with `body` as JSON and `headers`, run to its end. Raises ClientError."""
        return asyncio.run(self.request(method, path, body, headers))

    async def request(self, method: str, path: str, body: dict[str, Any] | None = None,
                      headers: dict[str, str] | None = None) -> Reply:  # fmt: skip
        address = self.located.address
        if address.socket is not None:
            connector: TCPConnector | UnixConnector = UnixConnector(path=str(address.socket))
        else:
            connector = TCPConnector(ssl=self._tls if self._tls is not None else True)
        headers = {**(headers or {}), "Authorization": f"Bearer {self._token}"}
        try:
            async with (
                ClientSession(connector=connector, headers=headers, timeout=TIMEOUT,
                              trust_env=False, cookie_jar=DummyCookieJar()) as session,
                session.request(method, address.url + path, json=body,
                                allow_redirects=False) as response,
            ):  # fmt: skip
                data: object = (
                    await response.json() if response.content_type.endswith("json") else {}
                )
                status = response.status
        except TimeoutError:
            raise self._failed(f"it didn't answer within {TIMEOUT.total:g} seconds") from None
        except (ClientConnectionError, OSError) as error:
            raise self._failed(_reason(error)) from None
        except ValueError:
            raise self._failed("its answer wasn't the room's") from None
        found = cast(dict[str, Any], data) if isinstance(data, dict) else {}
        return self._checked(Reply(status, found))

    def _failed(self, reason: str) -> ClientError:
        shown = self.located.address.shown
        return ClientError(f"Can't reach the server at {shown}: {reason}.",
                           "check that it runs with horkos token check, or wait for it to finish "
                           "starting or stopping, then try again.",
                           code="client.cant-connect")  # fmt: skip

    def _checked(self, reply: Reply) -> Reply:
        if reply.status == 401:
            raise ClientError(REFUSED, "run the command again.", code="client.refused")
        if reply.status >= 400:
            detail, code, fix = (reply.data.get(name) for name in ("detail", "code", "fix"))
            what = detail if isinstance(detail, str) else f"The server answered {reply.status}."
            code = code if isinstance(code, str) and code in CATALOGUE else "client.cant-connect"
            fix = fix if isinstance(fix, str) else "run horkos token check, then try again."
            raise ClientError(what, fix, code=code, status=reply.status)
        return reply


def _reason(error: BaseException) -> str:
    """Why a connection failed, in the system's words, without the exception's own text."""
    cause = getattr(error, "os_error", None) or error
    words = getattr(cause, "strerror", None)
    return str(words).lower() if words else type(cause).__name__
