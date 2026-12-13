"""app.py: the app's chain, its keys, and what it closes; create_app does no I/O."""

from pathlib import Path

import pytest

from horkos.server import create_app
from horkos.server.context import CONTEXT, SESSIONS, WEBSOCKETS
from tests.server.kit import client_for, make_app, server_context, sessions_for


def test_create_app_stores_the_context_and_sets_the_body_limit(tmp_path: Path) -> None:
    context = server_context(tmp_path, max_request_bytes=4096)
    sessions = sessions_for(context)
    app = create_app(context, sessions)
    assert app[CONTEXT] is context
    assert app[SESSIONS] is sessions
    assert len(app[WEBSOCKETS]) == 0
    assert app._client_max_size == 4096  # pyright: ignore[reportPrivateUsage]
    names = [getattr(each, "__qualname__", "") for each in app.middlewares]
    assert [name.split(".")[0] for name in names] == [
        "request_id",
        "proxy",
        "host_check",
        "origin_check",
        "access",
        "limits",
        "errors",
    ]


@pytest.mark.asyncio
async def test_cleanup_closes_the_ledger_once(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    ledger = app[CONTEXT].ledger
    async with client_for(app):
        assert not ledger.closed
    assert ledger.closed


@pytest.mark.asyncio
async def test_cleanup_leaves_an_already_closed_ledger_alone(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    async with client_for(app):
        app[CONTEXT].ledger.close()
    assert app[CONTEXT].ledger.closed
