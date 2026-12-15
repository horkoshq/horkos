"""ServerContext, what every route needs, and the typed keys that hold it on the app and requests.

Routes reach the config, the ledger, the clock and the version only through `request.app[CONTEXT]`,
never through globals, so a test builds an app around any context it likes. Each request carries a
RequestFacts under REQUEST: its id and the client, scheme and host as the proxy middleware worked
them out, for the checks, the access log and problem details. The WebSocket registry is here too,
under WEBSOCKETS, so any route that upgrades registers its socket for the orderly shutdown.
"""

import asyncio
import weakref
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from aiohttp import WSCloseCode, web

from horkos import __version__
from horkos.access import RefusalLog, Sessions
from horkos.config import LoadedConfig
from horkos.json_data import JsonData
from horkos.ledger import Clock, LedgerError, LedgerStore, system_clock
from horkos.logs import event
from horkos.output import ExitCode
from horkos.rooms import ReplayError, RoomService, start_rooms
from horkos.threads import Settings, ThreadService, start_threads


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
    state: Path | None = None
    """The state folder, for the automatic backups' scheduler; None in tests that need none."""
    rooms: RoomService = field(kw_only=True)
    """The rooms, and their one writer, loaded from the ledger by open_context."""
    threads: ThreadService = field(kw_only=True)
    """The threads and messages, and their one writer, which decides under the rooms' lock."""


class ServeError(Exception):
    """Why the server can't start, what to do about it, its code in horkos.errors, and the exit
    code. `detail` lines go under the error; `data` goes into the --json document. `error_id` is
    set once run_server has logged it, for the command to show."""

    def __init__(
        self,
        what: str,
        fix: str,
        *,
        code: str,
        exit_code: ExitCode = ExitCode.CONFIG,
        detail: tuple[str, ...] = (),
        data: Mapping[str, JsonData] | None = None,
    ) -> None:
        super().__init__(what)
        self.what, self.fix, self.code, self.exit_code = what, fix, code, exit_code
        self.detail, self.data = detail, dict(data or {})
        self.error_id = ""


def open_context(loaded: LoadedConfig, ledger: Path, state: Path | None = None) -> ServerContext:
    """The context, with the ledger at `ledger` opened, created or migrated, and its rooms, then its
    threads, loaded (horkos.rooms.start, horkos.threads.start). The state lock must be held."""
    try:
        store = LedgerStore.create(ledger, migrate="auto")
    except (LedgerError, OSError) as error:
        if isinstance(error, LedgerError):
            what, fix, code = error.what, error.fix, error.code
        else:
            what, fix, code = f"Can't open the ledger at {ledger}: {error}.", "", "ledger.cant-open"
        fix = fix or "check the ledger's path."
        raise ServeError(what, fix, code=code, exit_code=ExitCode.FAILED) from error
    if (done := store.migrated) is not None:
        event("ledger.migrated", f"Migrated the ledger from version {done.from_version} to "
              f"{done.to_version}; the backup is {done.backup}.", from_version=done.from_version,
              to_version=done.to_version, backup=done.backup)  # fmt: skip
    try:  # Horkos never guesses a room's or a thread's state: an impossible history stops it.
        rooms = start_rooms(store, loaded.config.rooms, system_clock)
        threads = start_threads(store, rooms, Settings.of(loaded.config), system_clock)
    except (ReplayError, LedgerError) as error:  # Threads' ReplayError is one of the rooms'.
        store.close()
        failed = ExitCode.FAILED
        raise ServeError(error.what, error.fix, code=error.code, exit_code=failed) from error
    return ServerContext(loaded, store, system_clock, __version__, state, rooms=rooms,
                         threads=threads)  # fmt: skip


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
    auth: str = "none"
    """Which credential the access step accepted: "token", "session:<8 hex of its digest>", or
    "none" for an open route, or a WebSocket that must still sign in. Never a value."""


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
        closing = [each.close(code=WSCloseCode.GOING_AWAY, message=b"Server stopping")
                   for each in list(self._open)]  # fmt: skip
        await asyncio.gather(*closing)


CONTEXT = web.AppKey("horkos.context", ServerContext)
"""The app's ServerContext."""

WEBSOCKETS = web.AppKey("horkos.websockets", WebSockets)
"""The app's WebSocket registry."""

SESSIONS = web.AppKey("horkos.sessions", Sessions)
"""The app's credentials: its access token's digest, sign-in codes and browser sessions."""

REFUSALS = web.AppKey("horkos.refusals", RefusalLog)
"""The app's refusal log: the first refusal per client and reason in full, then a summary."""

REQUEST = web.RequestKey("horkos.request", RequestFacts)
"""A request's RequestFacts. A cloned request shares the same object, so the access log, which
sees the request as it arrived, reads what the middlewares worked out."""
