"""Helpers for the server tests: a config, a context, an app with test-only routes, and a client.

The test-only routes live here and are never shipped: a slow request, a WebSocket, an echo of
what the server believes about a request, and two that raise. Every app accepts TOKEN, made at
run time, and client_for sends it on every request unless told not to.
"""

import asyncio
import json
import subprocess
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC
from pathlib import Path
from ssl import SSLContext

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from horkos.access import Sessions, new_access_token
from horkos.config import LoadedConfig, load_config
from horkos.files import FileService, FileStore, load_files
from horkos.files import Settings as FileSettings
from horkos.ledger import LedgerStore, system_clock
from horkos.rooms import RoomService, load_book
from horkos.server import ServerContext, create_app
from horkos.server.context import REQUEST, WEBSOCKETS
from horkos.server.logs import ACCESS, AccessLogger
from horkos.server.websocket_auth import authenticate_websocket, websocket_route
from horkos.threads import Settings, ThreadService, load_threads

ROLE = "roles/reviewer.md"
VERSION = "9.8.7-test"
LEAK = "/home/dana/secret/horkos/server.py line 12, horkos 9.8.7-test"
"""What the failing test route raises with: a path and a version that must never reach a client."""
TOKEN = new_access_token()
"""The access token every kit app accepts, made at run time, never written in a file."""
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def write_config(folder: Path, **server: object) -> Path:
    """horkos.yaml in `folder`, with its role file and `server` as its server section."""
    data = {
        "version": 2,
        "project": {"name": "Acme"},
        "operator": {"name": "Dana Ortiz", "handle": "dana"},
        "repos": [{"id": "acme", "path": "~/code/acme"}],
        "paths": {"state": "state"},
        "agents": [{"id": "reviewer", "role": ROLE}],
        "server": server,
    }
    (folder / "roles").mkdir(parents=True, exist_ok=True)
    (folder / ROLE).write_text("You review.\n", encoding="utf-8")
    file = folder / "horkos.yaml"
    file.write_text(json.dumps(data), encoding="utf-8")
    return file


def loaded_config(folder: Path, **server: object) -> LoadedConfig:
    return load_config(write_config(folder, **server), environ={}, cwd=folder)


OPENED: list[LedgerStore] = []
"""Every ledger server_context() opened, for conftest.py to close after each test: an app that
never starts never runs its cleanup, and Python 3.13 warns about an unclosed SQLite connection."""


def context_for(loaded: LoadedConfig, ledger: LedgerStore) -> ServerContext:
    """The one way the tests build a context: around `ledger`, with its rooms, threads and files
    read from it, as open_context does, the file store beside it, but no first room opened and
    no sweep, so a test's ledger holds only what it writes."""
    config = loaded.config
    rooms = RoomService(ledger, config.rooms, system_clock, UTC, load_book(ledger.reader))
    found = load_files(ledger.reader, rooms.book, config.files.id_prefix)
    store = FileStore.open(ledger.path.parent, config.files)
    files = FileService(ledger, rooms, store, FileSettings.of(config.files), found)
    book = load_threads(ledger.reader, rooms.book)
    threads = ThreadService(ledger, rooms, Settings.of(config), system_clock, book,
                            file_book=lambda: files.book)  # fmt: skip
    return ServerContext(loaded, ledger, lambda: 0, VERSION, rooms=rooms, threads=threads,
                         files=files)  # fmt: skip


def server_context(folder: Path, **server: object) -> ServerContext:
    ledger = LedgerStore.create(folder / "ledger.db")
    OPENED.append(ledger)
    return context_for(loaded_config(folder, **server), ledger)


async def echo(request: web.Request) -> web.Response:
    """What the server believes about the request, and the size of its body."""
    facts = request[REQUEST]
    body = await request.read()
    seen = {"client": facts.client, "scheme": facts.scheme, "host": facts.host}
    return web.json_response({**seen, "remote": request.remote, "size": len(body)})


SLOW_STARTED = web.AppKey("tests.slow_started", asyncio.Event)
"""Set once a slow request is in progress."""


async def slow(request: web.Request) -> web.Response:
    request.app[SLOW_STARTED].set()
    await asyncio.sleep(float(request.query.get("seconds", "1")))
    return web.Response(text="done")


@websocket_route
async def socket(request: web.Request) -> web.WebSocketResponse:
    """A WebSocket route as every one must be: it signs the socket in before anything else."""
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    request.app[WEBSOCKETS].add(ws)
    try:
        if not await authenticate_websocket(ws, request):
            return ws
        async for _ in ws:
            await ws.send_str("pong")
    finally:
        request.app[WEBSOCKETS].discard(ws)
    return ws


async def boom(request: web.Request) -> web.Response:
    raise RuntimeError(LEAK)


async def moved(request: web.Request) -> web.Response:
    raise web.HTTPFound("/healthz")


async def bad_json(request: web.Request) -> web.Response:
    """Says it's JSON and isn't: what a program that isn't the room might answer."""
    return web.Response(text="{not json", content_type="application/json")


def add_test_routes(app: web.Application) -> None:
    app[SLOW_STARTED] = asyncio.Event()
    app.router.add_route("*", "/test/echo", echo)
    app.router.add_route("*", "/test/slow", slow)
    app.router.add_get("/test/ws", socket)
    app.router.add_get("/test/boom", boom)
    app.router.add_get("/test/moved", moved)
    app.router.add_get("/test/bad-json", bad_json)


def sessions_for(context: ServerContext, clock: object = None) -> Sessions:
    """Sessions that accept TOKEN, with the context's idle hours and, when given, `clock`."""
    idle = context.config.config.server.session_idle_hours
    if clock is None:
        return Sessions(TOKEN, idle_hours=idle)
    return Sessions(TOKEN, idle_hours=idle, clock=clock)  # type: ignore[arg-type]


def make_app(folder: Path, **server: object) -> web.Application:
    """The real app, around a fresh context, accepting TOKEN, with the test-only routes."""
    context = server_context(folder, **server)
    app = create_app(context, sessions_for(context))
    add_test_routes(app)
    return app


type Client = TestClient[web.Request, web.Application]


@asynccontextmanager
async def client_for(
    app: web.Application, ssl: SSLContext | None = None, *, token: bool = True
) -> AsyncGenerator[Client]:
    """A client of `app`, served on 127.0.0.1 on a free port, over TLS with `ssl`, with the
    server's own access log, sending TOKEN on every request unless `token` is False."""
    server = TestServer(app)
    await server.start_server(ssl=ssl, access_log_class=AccessLogger, access_log=ACCESS)
    async with TestClient(server, headers=AUTH if token else None) as client:
        yield client


def self_signed(folder: Path) -> tuple[Path, Path]:
    """A throwaway certificate for localhost and 127.0.0.1, and its key, made with openssl."""
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(  # noqa: S603
        [  # noqa: S607
            "openssl", "req", "-x509", "-newkey", "ec",
            "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "1",
            "-subj", "/CN=localhost", "-keyout", str(key), "-out", str(cert),
            "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    key.chmod(0o600)
    return cert, key
