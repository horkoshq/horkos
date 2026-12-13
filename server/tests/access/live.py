"""A live room for the CLI's tests: a real app served from a thread, holding the state lock, with
its token file written and server.json recording where it listens, as horkos serve leaves them.

The commands under test call asyncio.run, so the server runs on a loop of its own in a thread.
The token is made at run time, here, and never written anywhere but the token file.
"""

import asyncio
import ssl
import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from aiohttp import web

from horkos.access import Sessions, new_access_token, remove_token, write_token
from horkos.config import load_config
from horkos.ledger import LedgerStore
from horkos.server import ServerContext, create_app
from horkos.state import SERVER, StateLock
from tests.server.kit import OPENED, VERSION, add_test_routes, write_config


@dataclass
class Live:
    """A running room: its config file, state folder, URL, token and credentials."""

    config: Path
    folder: Path
    url: str
    token: str
    sessions: Sessions
    app: web.Application


@contextmanager
def live_room(
    base: Path, *, socket: Path | None = None, tls: ssl.SSLContext | None = None, **server: object
) -> Generator[Live]:
    """A room served on 127.0.0.1 on a free port, over `tls` if given, or on `socket` alone,
    until the block ends."""
    config = write_config(base, **server)
    loaded = load_config(config, environ={}, cwd=base)
    folder = base / "state"
    folder.mkdir(mode=0o700, exist_ok=True)
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    with StateLock.acquire(folder, SERVER) as lock:
        token = new_access_token()
        write_token(folder, token)
        ledger = LedgerStore.create(folder / "ledger.db")
        OPENED.append(ledger)
        context = ServerContext(loaded, ledger, lambda: 0, VERSION)
        sessions = Sessions(
            token, idle_hours=loaded.config.server.session_idle_hours, folder=folder
        )
        app = create_app(context, sessions)
        add_test_routes(app)
        runner = web.AppRunner(app)

        async def start() -> str:
            await runner.setup()
            if socket is not None:
                await web.UnixSite(runner, str(socket)).start()
                return str(socket)
            await web.TCPSite(runner, "127.0.0.1", 0, ssl_context=tls).start()
            bound = cast(list[object], runner.addresses)
            port = next(int(cast(tuple[str, int], each)[1]) for each in bound
                        if isinstance(each, tuple))  # fmt: skip
            return f"{'https' if tls else 'http'}://127.0.0.1:{port}"

        try:
            where = asyncio.run_coroutine_threadsafe(start(), loop).result(10)
            lock.record(listening=(where,))
            yield Live(config, folder, where, token, sessions, app)
        finally:
            asyncio.run_coroutine_threadsafe(runner.cleanup(), loop).result(30)
            loop.call_soon_threadsafe(loop.stop)
            thread.join(10)
            loop.close()
            remove_token(folder)
