"""websocket_auth.py: a WebSocket signs in with its header, or, from a browser, with its first
message within 5 seconds; anything else closes with 4401 before the route does anything.

The last test walks the route table: every route marked websocket_route() must close a socket
that never signs in, and every other route must refuse a browser's headerless upgrade with 401.
That holds P1.3-3's live view, and any later WebSocket route, to authenticate_websocket().
"""

import base64
import json
import os
from pathlib import Path

import pytest
from aiohttp import WSMsgType, WSServerHandshakeError, web

from horkos.server import websocket_auth
from horkos.server.context import SESSIONS
from horkos.server.websocket_auth import CLOSE_CODE, is_websocket_route
from tests.server.kit import Client, client_for, make_app

pytestmark = pytest.mark.usefixtures("quick")


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    """Five seconds is the real wait; the tests wait a fifth of a second."""
    monkeypatch.setattr(websocket_auth, "AUTH_SECONDS", 0.2)


def own(client: Client) -> str:
    return f"http://127.0.0.1:{client.port}"


async def closed_with(client: Client, path: str, first: str | None) -> tuple[int, str]:
    """Open `path` as a browser would, send `first` if any, and return how the socket closed."""
    ws = await client.ws_connect(path, origin=own(client))
    if first is not None:
        await ws.send_str(first)
    message = await ws.receive(timeout=5)
    assert message.type == WSMsgType.CLOSE, message
    return int(message.data), str(message.extra)


@pytest.mark.asyncio
async def test_an_upgrade_with_the_header_passes(tmp_path: Path) -> None:
    """The CLI and the desktop app send Authorization: Bearer on the handshake, as on any call."""
    async with client_for(make_app(tmp_path)) as client:
        ws = await client.ws_connect("/test/ws")
        await ws.send_str("ping")
        assert (await ws.receive(timeout=5)).data == "pong"
        await ws.close()


@pytest.mark.asyncio
async def test_a_browser_that_signs_in_first_passes(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    session = app[SESSIONS].start_session(app[SESSIONS].issue_code())
    async with client_for(app, token=False) as client:
        ws = await client.ws_connect("/test/ws", origin=own(client))
        await ws.send_str(json.dumps({"type": "auth", "token": session}))
        await ws.send_str("ping")
        assert (await ws.receive(timeout=5)).data == "pong"
        await ws.close()


@pytest.mark.asyncio
async def test_a_browser_that_says_nothing_is_closed_with_4401(tmp_path: Path) -> None:
    """A page that opens the socket and waits, hoping to read the live view, gets nothing."""
    async with client_for(make_app(tmp_path), token=False) as client:
        code, reason = await closed_with(client, "/test/ws", None)
    assert code == CLOSE_CODE == 4401
    assert reason.startswith("Sign in first")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "first",
    ["ping", "{}", "[]", json.dumps({"type": "auth"}), json.dumps({"type": "x", "token": "y"}),
     json.dumps({"type": "auth", "token": "horkos_session_" + "A" * 43})],
)  # fmt: skip
async def test_a_wrong_first_message_is_closed_with_4401(tmp_path: Path, first: str) -> None:
    async with client_for(make_app(tmp_path), token=False) as client:
        code, _ = await closed_with(client, "/test/ws", first)
    assert code == 4401


@pytest.mark.asyncio
async def test_a_binary_first_message_is_closed_with_4401(tmp_path: Path) -> None:
    async with client_for(make_app(tmp_path), token=False) as client:
        ws = await client.ws_connect("/test/ws", origin=own(client))
        await ws.send_bytes(b"\x00")
        message = await ws.receive(timeout=5)
    assert (message.type, message.data) == (WSMsgType.CLOSE, 4401)


@pytest.mark.asyncio
async def test_an_expired_session_is_closed_with_its_reason(tmp_path: Path) -> None:
    app = make_app(tmp_path)
    sessions = app[SESSIONS]
    session = sessions.start_session(sessions.issue_code())
    assert session is not None
    sessions._expired[sessions.check(session).key] = None  # pyright: ignore[reportPrivateUsage]
    sessions.end_session(sessions.check(session).key, "idle")
    async with client_for(app, token=False) as client:
        code, reason = await closed_with(
            client, "/test/ws", json.dumps({"type": "auth", "token": session})
        )
    assert (code, reason.startswith("This session ended unused")) == (4401, True)


@pytest.mark.asyncio
async def test_a_cross_site_upgrade_is_still_403(tmp_path: Path) -> None:
    """origin_check runs before access: WebSocket hijacking from another site is 403 as before."""
    async with client_for(make_app(tmp_path), token=False) as client:
        with pytest.raises(WSServerHandshakeError) as caught:
            await client.ws_connect("/test/ws", origin="https://evil.example")
    assert caught.value.status == 403


@pytest.mark.asyncio
async def test_an_upgrade_with_neither_header_nor_origin_is_401(tmp_path: Path) -> None:
    """A program on this machine that isn't a browser must send the token on the handshake."""
    async with client_for(make_app(tmp_path), token=False) as client:
        with pytest.raises(WSServerHandshakeError) as caught:
            await client.ws_connect("/test/ws")
    assert caught.value.status == 401


@pytest.mark.asyncio
async def test_every_websocket_route_must_sign_in_first(tmp_path: Path) -> None:
    """Walks the route table. A marked route that upgrades without calling
    authenticate_websocket() would leave the socket open here; an unmarked route lets no
    headerless browser upgrade through at all."""
    app = make_app(tmp_path)
    marked = {r.resource.canonical for r in app.router.routes()  # type: ignore[union-attr]
              if is_websocket_route(r.handler)}  # fmt: skip
    unmarked = {r.resource.canonical for r in app.router.routes()  # type: ignore[union-attr]
                if r.method in ("GET", "*") and not is_websocket_route(r.handler)}  # fmt: skip
    assert marked == {"/test/ws"}
    async with client_for(app, token=False) as client:
        for path in sorted(marked):
            assert (await closed_with(client, path, None))[0] == 4401, path
        for path in sorted(unmarked):
            headers = {"Upgrade": "websocket", "Connection": "Upgrade", "Origin": own(client),
                       "Sec-WebSocket-Key": base64.b64encode(os.urandom(16)).decode(),
                       "Sec-WebSocket-Version": "13"}  # fmt: skip
            response = await client.get(path, headers=headers)
            if path not in ("/healthz", "/sign-in", "/sign-in.js"):
                assert response.status == 401, path


def test_the_mark_is_only_what_websocket_route_sets() -> None:
    async def plain(request: web.Request) -> web.Response:
        return web.Response()

    assert not is_websocket_route(plain)
    assert is_websocket_route(websocket_auth.websocket_route(plain))
