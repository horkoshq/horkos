"""routes.py: /healthz, and the only routes the server ships."""

from pathlib import Path

import pytest

from horkos.server import create_app
from tests.server.kit import client_for, make_app, server_context, sessions_for


@pytest.mark.asyncio
async def test_healthz_is_ok_while_the_ledger_is_open(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path)) as client:
        response = await client.get("/healthz")
        assert response.status == 200
        assert await response.json() == {"status": "ok"}
        assert response.content_type == "application/json"


@pytest.mark.asyncio
async def test_healthz_is_503_with_a_problem_once_the_ledger_is_closed(tmp_path: Path) -> None:
    context = server_context(tmp_path)
    async with client_for(create_app(context, sessions_for(context))) as client:
        context.ledger.close()
        response = await client.get("/healthz")
        assert response.status == 503
        assert response.content_type == "application/problem+json"
        assert (await response.json())["detail"] == (
            "The room's ledger is closed, so the server can't serve."
        )


THREADS = "/api/rooms/{room}/threads"
THREAD = THREADS + "/{thread}"


def test_the_shipped_app_has_only_these_routes(tmp_path: Path) -> None:
    context = server_context(tmp_path)
    app = create_app(context, sessions_for(context))
    routes = {(route.method, route.resource.canonical) for route in app.router.routes()}  # type: ignore[union-attr]
    assert routes == {
        ("GET", "/healthz"), ("HEAD", "/healthz"),
        ("GET", "/sign-in"), ("HEAD", "/sign-in"), ("GET", "/sign-in.js"), ("HEAD", "/sign-in.js"),
        ("POST", "/api/auth/sign-in-codes"), ("POST", "/api/auth/session"),
        ("GET", "/api/auth/session"), ("HEAD", "/api/auth/session"),
        ("DELETE", "/api/auth/session"), ("POST", "/api/auth/token/rotate"),
        ("GET", "/api/repos"), ("HEAD", "/api/repos"),
        ("GET", "/api/rooms"), ("HEAD", "/api/rooms"), ("POST", "/api/rooms"),
        ("GET", "/api/rooms/{room}"), ("HEAD", "/api/rooms/{room}"),
        ("PATCH", "/api/rooms/{room}"), ("GET", "/api/rooms/{room}/history"),
        ("HEAD", "/api/rooms/{room}/history"), ("POST", "/api/rooms/{room}/pause"),
        ("POST", "/api/rooms/{room}/resume"), ("POST", "/api/rooms/{room}/end"),
        ("GET", THREADS), ("HEAD", THREADS), ("POST", THREADS),
        ("GET", THREAD), ("HEAD", THREAD), ("PATCH", THREAD),
        ("GET", THREAD + "/history"), ("HEAD", THREAD + "/history"),
        ("POST", THREAD + "/tags"), ("POST", THREAD + "/complete"), ("POST", THREAD + "/reopen"),
        ("GET", THREAD + "/messages"), ("HEAD", THREAD + "/messages"),
        ("POST", THREAD + "/messages"),
        ("GET", "/api/messages/{message}"), ("HEAD", "/api/messages/{message}"),
        ("GET", "/api/rooms/{room}/files"), ("HEAD", "/api/rooms/{room}/files"),
        ("POST", "/api/rooms/{room}/files"), ("GET", "/api/files/{file}"),
        ("HEAD", "/api/files/{file}"), ("GET", "/api/files/{file}/content"),
        ("HEAD", "/api/files/{file}/content"),
    }  # fmt: skip
