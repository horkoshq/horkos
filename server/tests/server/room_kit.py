"""Helpers for the rooms API tests: an app whose config has a rooms section, and short calls."""

import json
from pathlib import Path
from typing import Any

from aiohttp import web

from horkos.config import load_config
from horkos.ledger import LedgerStore
from horkos.server import create_app
from tests.server.kit import OPENED, Client, context_for, sessions_for, write_config


def rooms_app(folder: Path, **rooms: Any) -> web.Application:
    """The real app around a fresh ledger, with `rooms` as its config's rooms section."""
    file = write_config(folder)
    data = json.loads(file.read_text(encoding="utf-8"))
    file.write_text(json.dumps({**data, "rooms": rooms}), encoding="utf-8")
    ledger = LedgerStore.create(folder / "ledger.db")
    OPENED.append(ledger)
    context = context_for(load_config(file, environ={}, cwd=folder), ledger)
    return create_app(context, sessions_for(context))


async def post(client: Client, path: str, body: object = None, **headers: str) -> tuple[int, Any]:
    """POST `body` as JSON, or nothing when it's None: the status and the JSON answer."""
    response = await client.post(path, json=body, headers=headers or None)
    return response.status, await response.json()


async def made(client: Client, **body: Any) -> dict[str, Any]:
    """A new room, opened with `body`: its JSON."""
    status, answer = await post(client, "/api/rooms", body)
    assert status == 201, answer
    return answer["room"]
