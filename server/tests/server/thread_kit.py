"""Helpers for the threads and messages API tests: an app whose config has threads and messages
sections, a room opened, and short calls that give the status and the JSON answer."""

import json
from pathlib import Path
from typing import Any

from aiohttp import web

from horkos.config import load_config
from horkos.ledger import LedgerStore
from horkos.rooms import Create
from horkos.server import create_app
from horkos.server.context import CONTEXT
from tests.server.kit import OPENED, Client, context_for, sessions_for, write_config

ROOM = "/api/rooms/R-1"
THREADS = ROOM + "/threads"


def threads_app(folder: Path, sections: dict[str, Any] | None = None) -> web.Application:
    """The real app around a fresh ledger, with `sections` added to its config, and R-1 open."""
    file = write_config(folder)
    data = json.loads(file.read_text(encoding="utf-8"))
    file.write_text(json.dumps({**data, **(sections or {})}), encoding="utf-8")
    ledger = LedgerStore.create(folder / "ledger.db")
    OPENED.append(ledger)
    context = context_for(load_config(file, environ={}, cwd=folder), ledger)
    app = create_app(context, sessions_for(context))
    context.rooms.handle(Create(by="dana", via="token"))
    return app


def ledger_of(app: web.Application) -> LedgerStore:
    return app[CONTEXT].ledger


async def call(client: Client, method: str, path: str, body: object = None,
               **headers: str) -> tuple[int, Any, Any]:  # fmt: skip
    """`method` `path` with `body` as JSON, or none: the status, the JSON answer and headers."""
    response = await client.request(method, path, json=body, headers=headers or None)
    return response.status, await response.json(), response.headers


async def opened(client: Client, title: str, **body: Any) -> dict[str, Any]:
    status, answer, _ = await call(client, "POST", THREADS, {"title": title, **body})
    assert status == 201, answer
    return answer["thread"]


async def posted(client: Client, thread: str, text: str, **headers: str) -> dict[str, Any]:
    status, answer, _ = await call(client, "POST", f"{THREADS}/{thread}/messages", {"text": text},
                                   **headers)  # fmt: skip
    assert status == 201, answer
    return answer["message"]
