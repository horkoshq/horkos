"""Step 5, access: every route but the four open ones refuses a request without a credential.

The walk goes over the router itself, the shipped routes and the test-only ones, so a route a
later unit adds and forgets nothing about is held to the same rule the day it lands.
"""

from pathlib import Path
from typing import Any, cast

import pytest
from aiohttp import web

from horkos.server import create_app
from horkos.server.context import SESSIONS
from horkos.server.middleware.access import ACCESS_TOKEN_ONLY, OPEN_ROUTES
from tests.log_kit import Logs
from tests.server.kit import (
    TOKEN,
    Client,
    add_test_routes,
    client_for,
    server_context,
    sessions_for,
)

REALM = 'Bearer realm="horkos"'


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def app_with_clock(folder: Path, clock: Clock) -> web.Application:
    context = server_context(folder)
    app = create_app(context, sessions_for(context, clock))
    add_test_routes(app)
    return app


def guarded_routes(app: web.Application) -> list[tuple[str, str]]:
    """Every route but the open ones, as a method and a path: the whole surface a stranger sees."""
    found: set[tuple[str, str]] = set()
    for route in app.router.routes():
        assert route.resource is not None
        method = "GET" if route.method == "*" else route.method
        key = ("GET" if method == "HEAD" else method, route.resource.canonical)
        if key not in OPEN_ROUTES:
            found.add((method, route.resource.canonical))
    return sorted(found)


async def send(client: Client, method: str, path: str, **headers: str) -> tuple[int, Any, str]:
    response = await client.request(method, path, headers=headers)
    body: Any = await response.json() if method != "HEAD" else {}
    return response.status, body, response.headers.get("WWW-Authenticate", "")


@pytest.mark.asyncio
async def test_every_guarded_route_refuses_each_bad_credential(tmp_path: Path) -> None:
    """A route that forgets the check: with no credential, a wrong one, one in the URL or an
    expired session, every route not in OPEN_ROUTES refuses, and never echoes a value."""
    clock = Clock()
    app = app_with_clock(tmp_path, clock)
    sessions = app[SESSIONS]
    stale = sessions.start_session(sessions.issue_code())
    assert stale is not None
    clock.now += 12 * 3600 + 1
    routes = guarded_routes(app)
    assert ("POST", "/api/auth/token/rotate") in routes
    assert ("GET", "/test/echo") in routes
    wrong = "horkos_local_" + "A" * 43
    async with client_for(app, token=False) as client:
        for method, path in routes:
            status, body, challenge = await send(client, method, path)
            assert (status, challenge) == (401, REALM), (method, path)
            if body:
                assert body["code"] == "auth.missing"
            status, body, challenge = await send(client, method, path,
                                                 Authorization=f"Bearer {wrong}")  # fmt: skip
            assert (status, challenge) == (401, f'{REALM}, error="invalid_token"'), (method, path)
            assert wrong not in str(body)
            status, body, _ = await send(client, method, f"{path}?access_token={TOKEN}")
            assert status == 400, (method, path)
            assert TOKEN not in str(body)
            status, body, challenge = await send(client, method, path,
                                                 Authorization=f"Bearer {stale}")  # fmt: skip
            assert (status, challenge) == (401, f'{REALM}, error="invalid_token"'), (method, path)
            if body:
                assert body["code"] == "auth.session-expired"


@pytest.mark.asyncio
async def test_the_401_bodies_name_the_fix_and_never_echo_a_value(tmp_path: Path) -> None:
    """A refusal that said whether a value was close, or showed it back, would help a guesser."""
    app = app_with_clock(tmp_path, Clock())
    near = TOKEN[:-1] + ("A" if TOKEN[-1] != "A" else "B")
    async with client_for(app, token=False) as client:
        _, missing, _ = await send(client, "GET", "/test/echo")
        _, unknown, _ = await send(client, "GET", "/test/echo", Authorization=f"Bearer {near}")
    assert missing["detail"].startswith("This request needs the room's access token.")
    assert "run horkos open" in missing["detail"]
    assert unknown["detail"].startswith("The access token or session isn't this server's.")
    assert unknown["code"] == "auth.invalid"
    assert near not in str(unknown)
    assert TOKEN not in str(unknown)


@pytest.mark.asyncio
async def test_an_unknown_path_is_401_not_404(tmp_path: Path) -> None:
    """A stranger probing for routes learns nothing: without a credential, every path is 401."""
    async with client_for(app_with_clock(tmp_path, Clock()), token=False) as stranger:
        assert (await stranger.get("/api/secret-route")).status == 401
        assert (await stranger.put("/healthz")).status == 401  # 405 for the operator only.
    (tmp_path / "b").mkdir()
    async with client_for(app_with_clock(tmp_path / "b", Clock())) as operator:
        assert (await operator.get("/api/secret-route")).status == 404
        assert (await operator.put("/healthz")).status == 405


@pytest.mark.asyncio
async def test_the_open_routes_need_nothing(tmp_path: Path) -> None:
    assert set(OPEN_ROUTES) == {("GET", "/healthz"), ("GET", "/sign-in"), ("GET", "/sign-in.js"),
                                ("POST", "/api/auth/session")}  # fmt: skip
    async with client_for(app_with_clock(tmp_path, Clock()), token=False) as client:
        for path in ("/healthz", "/sign-in", "/sign-in.js"):
            assert (await client.get(path)).status == 200
            assert (await client.head(path)).status == 200
        assert (await client.post("/api/auth/session", json={"code": "x"})).status == 400


@pytest.mark.asyncio
async def test_a_credential_in_the_url_is_refused_even_on_an_open_route(tmp_path: Path) -> None:
    """A token in an address is in a log or a history already: the server says so, with 400."""
    async with client_for(app_with_clock(tmp_path, Clock())) as client:
        response = await client.get(f"/healthz?t={TOKEN}")
        body = await response.json()
        assert (response.status, body["code"]) == (400, "auth.in-url")
        assert response.headers["WWW-Authenticate"] == f'{REALM}, error="invalid_request"'
        assert TOKEN not in str(body)


@pytest.mark.asyncio
async def test_a_session_cant_do_what_only_the_token_may(tmp_path: Path) -> None:
    """A stolen browser session can't make more sessions or rotate the operator out."""
    only = {("POST", "/api/auth/sign-in-codes"), ("POST", "/api/auth/token/rotate")}
    assert only == ACCESS_TOKEN_ONLY
    app = app_with_clock(tmp_path, Clock())
    session = app[SESSIONS].start_session(app[SESSIONS].issue_code())
    async with client_for(app, token=False) as client:
        for path in ("/api/auth/sign-in-codes", "/api/auth/token/rotate"):
            response = await client.post(path, headers={"Authorization": f"Bearer {session}"})
            assert response.status == 403
            assert (await response.json())["code"] == "auth.token-only"
            assert response.headers["WWW-Authenticate"].endswith('error="insufficient_scope"')
    assert app[SESSIONS].check(TOKEN).kind == "token"  # Not rotated.


@pytest.mark.asyncio
async def test_the_access_log_says_which_credential_acted(tmp_path: Path, logs: Logs) -> None:
    """The log names the credential, never its value: token, session:<8 hex> or none."""
    app = app_with_clock(tmp_path, Clock())
    session = app[SESSIONS].start_session(app[SESSIONS].issue_code())
    async with client_for(app) as client:
        await client.get("/test/echo")
        await client.get("/test/echo", headers={"Authorization": f"Bearer {session}"})
        await client.get("/healthz", headers={"Authorization": ""})
    lines = logs.lines()
    completed = logs.events("request.completed")
    auths = [str(cast(dict[str, Any], line["fields"])["auth"]) for line in completed]
    assert auths[0] == "token"
    assert auths[1].startswith("session:")
    assert auths[2] == "none"
    assert len(auths[1]) == len("session:") + 8
    assert TOKEN not in str(lines)
    assert str(session) not in str(lines)
