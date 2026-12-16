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

upload sends one file as the raw body, streamed from disk and never read whole, with its
Content-Length, since the upload route refuses a body with no length (411). aiohttp sends an open
binary file as an IOBasePayload, read DEFAULT_CHUNK_SIZE at a time in a worker thread, and sets
Content-Length from its size, os.fstat(fileno).st_size less its position, only when the request
has none; a body of unknown size, such as an async iterator, goes chunked ("enable chunked
encoding if needed", ClientRequest.update_body_from_data). So the length is set here, from the
open file's own size, and the file sent is the one measured. Its timeout grows with the size:
connect 3 s, and a total of 10 s plus 1 s per MiB. The server is on this machine, so a slow
upload means something is wrong and shouldn't hang the command, but 25 MiB, files.max_bytes' top,
gets 35 s and never times out. Sources, checked 15 Dec 2026:
https://docs.aiohttp.org/en/stable/_modules/aiohttp/client_reqrep.html (update_body_from_data),
https://docs.aiohttp.org/en/stable/_modules/aiohttp/payload.html (IOBasePayload.size) and
https://docs.aiohttp.org/en/stable/client_reference.html#aiohttp.ClientTimeout (total, connect).
"""

import asyncio
import os
import ssl
from dataclasses import dataclass, field
from typing import Any, BinaryIO, cast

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
MIB = 1024 * 1024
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

    def send_file(self, path: str, file: BinaryIO, headers: dict[str, str] | None = None) -> Reply:
        """upload, run to its end. Raises ClientError."""
        return asyncio.run(self.upload(path, file, headers))

    async def request(self, method: str, path: str, body: dict[str, Any] | None = None,
                      headers: dict[str, str] | None = None) -> Reply:  # fmt: skip
        return await self._exchange(method, path, headers or {}, TIMEOUT, json=body)

    async def upload(self, path: str, file: BinaryIO, headers: dict[str, str] | None = None
                     ) -> Reply:  # fmt: skip
        """POST the open binary `file`, from its start, as the body, with its Content-Length.
        aiohttp closes the file object it sends, so it's sent a copy on a duplicate descriptor,
        opened anew at its start: `file` stays open, and a retry sends it all again. The copy's
        own seek moves the shared position, which `file`'s buffer may hide from its own."""
        size = os.fstat(file.fileno()).st_size
        sent = {**(headers or {}), "Content-Length": str(size)}
        with open(os.dup(file.fileno()), "rb") as body:
            body.seek(0)
            return await self._exchange("POST", path, sent, upload_timeout(size), data=body)

    async def _exchange(self, method: str, path: str, headers: dict[str, str],
                        timeout: ClientTimeout, **body: Any) -> Reply:  # fmt: skip
        address = self.located.address
        if address.socket is not None:
            connector: TCPConnector | UnixConnector = UnixConnector(path=str(address.socket))
        else:
            connector = TCPConnector(ssl=self._tls if self._tls is not None else True)
        headers = {**headers, "Authorization": f"Bearer {self._token}"}
        try:
            async with (
                ClientSession(connector=connector, headers=headers, timeout=timeout,
                              trust_env=False, cookie_jar=DummyCookieJar()) as session,
                session.request(method, address.url + path, allow_redirects=False,
                                **body) as response,
            ):  # fmt: skip
                data: object = (
                    await response.json() if response.content_type.endswith("json") else {}
                )
                status = response.status
        except TimeoutError:
            raise self._failed(f"it didn't answer within {timeout.total:g} seconds") from None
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


def upload_timeout(size: int) -> ClientTimeout:
    """An upload's limits: connect 3 s, and a total of 10 s plus 1 s per MiB of `size`."""
    return ClientTimeout(total=10 + size / MIB, connect=3)


def _reason(error: BaseException) -> str:
    """Why a connection failed, in the system's words, without the exception's own text."""
    cause = getattr(error, "os_error", None) or error
    words = getattr(cause, "strerror", None)
    return str(words).lower() if words else type(cause).__name__
