"""authenticate_websocket(): how a browser's WebSocket signs in, since it can't send a header.

A browser page can't set an Authorization header on a WebSocket handshake: `new WebSocket(url,
protocols)` takes nothing else. So the access step lets a handshake through with no header only
to a route marked websocket_route(), and only with an Origin that origin_check held to the
server's own or an allowed one. The route then calls authenticate_websocket(ws, request) right
after ws.prepare(), before it sends or reads anything else. It waits up to AUTH_SECONDS for the
first message, `{"type": "auth", "token": "<session token>"}`; a missing, wrong or late one
closes the socket with code 4401 (in the 4000 to 4999 range RFC 6455 leaves to applications)
and a plain reason. A client that sent the header on the handshake, such as the CLI, the desktop
app or the MCP server, was checked by the access step already, and passes at once.

**Every WebSocket route must be registered with websocket_route() and call this first.** A route
that upgrades without the mark is safe, since no browser handshake reaches it without a header,
but no browser can use it either; tests/server/test_websocket_auth.py walks the route table and
proves every marked route closes an unauthenticated socket with 4401 (P1.3-3's live view too).
Sources, checked 13 Dec 2026: https://developer.mozilla.org/en-US/docs/Web/API/WebSocket/WebSocket,
https://docs.aiohttp.org/en/stable/web_reference.html#aiohttp.web.WebSocketResponse.receive and
https://www.rfc-editor.org/rfc/rfc6455#section-7.4.2
"""

import json
from collections.abc import Callable
from typing import Any, cast

from aiohttp import WSMessage, WSMsgType, web

from horkos.access.refusals import Reason
from horkos.server.context import REFUSALS, REQUEST, SESSIONS

AUTH_SECONDS = 5.0
"""How long a browser's socket has to send its session."""
CLOSE_CODE = 4401
"""The close code for a socket that didn't sign in: 4000 plus HTTP's 401."""
MARK = "horkos_websocket_route"
REASONS: dict[str, bytes] = {
    "missing": b"Sign in first: send the session as the first message, within 5 seconds.",
    "unknown": b"That session isn't this server's. Run horkos open to sign in again.",
    "expired": b"This session ended unused. Run horkos open to sign in again.",
}
"""Each close reason, under the 123 bytes a close frame allows."""


def websocket_route[H: Callable[..., Any]](handler: H) -> H:
    """Mark `handler` as a WebSocket route that calls authenticate_websocket() first."""
    setattr(handler, MARK, True)
    return handler


def is_websocket_route(handler: object) -> bool:
    return getattr(handler, MARK, False) is True


def _token(message: WSMessage) -> str | None:
    """The token in an auth message, or None for anything else."""
    if message.type != WSMsgType.TEXT:
        return None
    try:
        data = json.loads(cast(str, message.data))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    fields = cast(dict[str, object], data)
    token = fields.get("token")
    return token if fields.get("type") == "auth" and isinstance(token, str) else None


async def authenticate_websocket(ws: web.WebSocketResponse, request: web.Request) -> bool:
    """Sign in the prepared socket `ws`: True once it proved itself, or False once it's closed
    with 4401. A handshake that carried the header passes at once."""
    facts = request[REQUEST]
    if facts.auth != "none":
        return True
    reason: Reason = "missing"
    try:
        token = _token(await ws.receive(timeout=AUTH_SECONDS))
    except TimeoutError:
        token = None
    if token is not None:
        verdict = request.app[SESSIONS].check(token)
        if verdict.accepted:
            facts.auth = verdict.label
            return True
        reason = "expired" if verdict.kind == "expired" else "unknown"
    request.app[REFUSALS].record(reason, "WEBSOCKET", request.rel_url.path, facts.client)
    await ws.close(code=CLOSE_CODE, message=REASONS[reason])
    return False
