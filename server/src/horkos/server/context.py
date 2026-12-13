"""ServerContext, what every route needs, and the typed keys that hold it on the app and requests.

Routes reach the config, the ledger, the clock and the version only through `request.app[CONTEXT]`,
never through globals, so a test builds an app around any context it likes. Each request carries a
RequestFacts under REQUEST: its id and the client, scheme and host as the proxy middleware worked
them out, for the checks, the access log and problem details. The WebSocket registry is here too,
under WEBSOCKETS, so any route that upgrades registers its socket for the orderly shutdown.
"""

import asyncio
import logging
import weakref
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from aiohttp import WSCloseCode, web

from horkos import __version__
from horkos.config import LoadedConfig
from horkos.json_data import JsonData
from horkos.ledger import Clock, LedgerError, LedgerStore, system_clock
from horkos.output import ExitCode

LOG = logging.getLogger("horkos.server")


@dataclass(frozen=True, slots=True)
class ServerContext:
    """What routes need: the checked config, the open ledger, a clock and the server's version.
    Frozen, so no route can swap one out from under another."""

    config: LoadedConfig
    ledger: LedgerStore
    clock: Clock
    """The time now, in microseconds since 1970-01-01 UTC, as the ledger counts it."""
    version: str
    """The server's version. It is never sent in a response."""


class ServeError(Exception):
    """Why the server can't start, what to do about it, and the exit code. `detail` lines go
    under the error; `data` goes into the --json document."""

    def __init__(
        self,
        what: str,
        fix: str,
        code: ExitCode = ExitCode.CONFIG,
        detail: tuple[str, ...] = (),
        data: Mapping[str, JsonData] | None = None,
    ) -> None:
        super().__init__(what)
        self.what, self.fix, self.code = what, fix, code
        self.detail, self.data = detail, dict(data or {})


def open_context(loaded: LoadedConfig, ledger: Path) -> ServerContext:
    """The context, with the ledger at `ledger` opened, created or migrated. The state folder's
    lock must be held already."""
    try:
        store = LedgerStore.create(ledger, migrate="auto")
    except (LedgerError, OSError) as error:
        what, fix = (error.what, error.fix) if isinstance(error, LedgerError) else (str(error), "")
        raise ServeError(what, fix or "check the ledger's path.", ExitCode.FAILED) from None
    if (done := store.migrated) is not None:
        LOG.info(
            "Migrated the ledger",
            extra={
                "fields": {
                    "from_version": done.from_version,
                    "to_version": done.to_version,
                    "backup": str(done.backup),
                }
            },
        )
    return ServerContext(loaded, store, system_clock, __version__)


@dataclass(slots=True)
class RequestFacts:
    """What the server worked out about one request. The request id middleware makes it; the
    proxy middleware fills in the client, the scheme and the host it believes."""

    request_id: str
    client: str = ""
    """The client's address: the peer's, or a trusted proxy's X-Forwarded-For. "unix" for a
    socket peer whose proxy isn't trusted."""
    scheme: str = "http"
    host: str = ""


class WebSockets:
    """The open WebSockets, so the shutdown can close each one with 1001 (going away) instead of
    cutting it off. A route that upgrades adds its socket and discards it when it ends."""

    def __init__(self) -> None:
        self._open: weakref.WeakSet[web.WebSocketResponse] = weakref.WeakSet()

    def add(self, socket: web.WebSocketResponse) -> None:
        self._open.add(socket)

    def discard(self, socket: web.WebSocketResponse) -> None:
        self._open.discard(socket)

    def __len__(self) -> int:
        return len(self._open)

    async def close_all(self) -> None:
        """Close every open WebSocket with 1001, all at once."""
        sockets = list(self._open)
        await asyncio.gather(
            *(
                each.close(code=WSCloseCode.GOING_AWAY, message=b"Server stopping")
                for each in sockets
            )
        )


CONTEXT = web.AppKey("horkos.context", ServerContext)
"""The app's ServerContext."""

WEBSOCKETS = web.AppKey("horkos.websockets", WebSockets)
"""The app's WebSocket registry."""

REQUEST = web.RequestKey("horkos.request", RequestFacts)
"""A request's RequestFacts. A cloned request shares the same object, so the access log, which
sees the request as it arrived, reads what the middlewares worked out."""
