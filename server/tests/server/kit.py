"""Helpers for the server tests: a config, a context, an app with test-only routes, and a client.

The test-only routes live here and are never shipped: a slow request, a WebSocket, an echo of
what the server believes about a request, and two that raise.
"""

import asyncio
import json
import subprocess
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from ssl import SSLContext

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from horkos.config import LoadedConfig, load_config
from horkos.ledger import LedgerStore
from horkos.server import ServerContext, create_app
from horkos.server.context import REQUEST, WEBSOCKETS
from horkos.server.logs import ACCESS, AccessLogger

ROLE = "roles/reviewer.md"
VERSION = "9.8.7-test"
LEAK = "/home/dana/secret/horkos/server.py line 12, horkos 9.8.7-test"
"""What the failing test route raises with: a path and a version that must never reach a client."""


def write_config(folder: Path, **server: object) -> Path:
    """horkos.yaml in `folder`, with its role file and `server` as its server section."""
    data = {
        "version": 1,
        "project": {"name": "Acme"},
        "operator": {"name": "Dana Ortiz", "handle": "dana"},
        "paths": {"checkout": "~/code/acme", "state": "state"},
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


def server_context(folder: Path, **server: object) -> ServerContext:
    ledger = LedgerStore.create(folder / "ledger.db")
    OPENED.append(ledger)
    return ServerContext(loaded_config(folder, **server), ledger, lambda: 0, VERSION)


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


async def socket(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    request.app[WEBSOCKETS].add(ws)
    try:
        async for _ in ws:
            await ws.send_str("pong")
    finally:
        request.app[WEBSOCKETS].discard(ws)
    return ws


async def boom(request: web.Request) -> web.Response:
    raise RuntimeError(LEAK)


async def moved(request: web.Request) -> web.Response:
    raise web.HTTPFound("/healthz")


def add_test_routes(app: web.Application) -> None:
    app[SLOW_STARTED] = asyncio.Event()
    app.router.add_route("*", "/test/echo", echo)
    app.router.add_route("*", "/test/slow", slow)
    app.router.add_get("/test/ws", socket)
    app.router.add_get("/test/boom", boom)
    app.router.add_get("/test/moved", moved)


def make_app(folder: Path, **server: object) -> web.Application:
    """The real app, around a fresh context, with the test-only routes."""
    app = create_app(server_context(folder, **server))
    add_test_routes(app)
    return app


type Client = TestClient[web.Request, web.Application]


@asynccontextmanager
async def client_for(app: web.Application, ssl: SSLContext | None = None) -> AsyncGenerator[Client]:
    """A client of `app`, served on 127.0.0.1 on a free port, over TLS with `ssl`, with the
    server's own access log."""
    server = TestServer(app)
    await server.start_server(ssl=ssl, access_log_class=AccessLogger, access_log=ACCESS)
    async with TestClient(server) as client:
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
