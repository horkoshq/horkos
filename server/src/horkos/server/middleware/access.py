"""Step 5, access: every request but four proves it comes from the operator.

What it protects against: anyone but the operator using the room. That's another user's program
on this machine, which can reach a loopback port, and any request a browser sends to 127.0.0.1
that the Origin check lets through, as one with no Origin is. Whoever can call the room can
eventually give GO, start agents that have a shell, and read the whole history.

The rule (docs/adr/0009-local-access-token.md):
- OPEN_ROUTES need no credential, each for the reason it gives.
- Every other request, unknown paths and WebSocket upgrades included, carries the access token or
  a browser session as `Authorization: Bearer <value>`. An unknown path without one gets 401, not
  404, so the room never shows a stranger its routes. The route is the one the router matched
  before the middlewares ran, never the raw path, so no spelling of a path reaches another route.
- ACCESS_TOKEN_ONLY needs the token itself: a stolen browser session can't make more sessions or
  lock the operator out.
- A credential in the address is refused with 400, wherever it is, and never logged.
- A browser can't set headers on a WebSocket handshake. So an upgrade with no header passes only to
  a route marked websocket_route(), and only with an Origin, which origin_check, the step before,
  has already held to the server's own or an allowed one. That route must then call
  authenticate_websocket() (horkos.server.websocket_auth) before anything else. An upgrade with
  neither header nor Origin is refused with 401.

A refusal is 401 with `WWW-Authenticate: Bearer realm="horkos"`, plus error="invalid_token" when a
credential was sent but is wrong or expired (RFC 6750, section 3.1), and a problem detail whose
text names what was missing and the fix (horkos.access.refusals). It runs after host_check and
origin_check, so a rebound host (421) or a cross-site request (403) is refused before any
credential is looked at, and those refusals never reveal whether one was right. The request's
RequestFacts gets `auth`: "token" or "session:<8 hex>", for the access log and later the ledger.
Middleware source, checked 13 Dec 2026: https://docs.aiohttp.org/en/stable/web_advanced.html#middlewares
"""

from aiohttp import web
from aiohttp.typedefs import Handler, Middleware

from horkos.access import bearer, in_url, refusal
from horkos.access.checks import IN_URL, INVALID, REALM, TOKEN_ONLY
from horkos.access.refusals import Reason
from horkos.config import ServerSection
from horkos.server.context import REFUSALS, REQUEST, SESSIONS
from horkos.server.problems import problem
from horkos.server.websocket_auth import is_websocket_route

OPEN_ROUTES: dict[tuple[str, str], str] = {
    ("GET", "/healthz"): "Service managers and proxies need it, and it reveals nothing.",
    ("GET", "/sign-in"): "The page that turns a sign-in code into a browser session.",
    ("GET", "/sign-in.js"): "The sign-in page's script, which a page can't load with a header.",
    ("POST", "/api/auth/session"): "It takes a sign-in code, which is its own proof.",
}
"""The routes anyone may call, each with its reason. HEAD is read as GET."""
ACCESS_TOKEN_ONLY = frozenset({("POST", "/api/auth/sign-in-codes"),
                               ("POST", "/api/auth/token/rotate")})  # fmt: skip
"""The routes a browser session may not call: making sign-in codes, and rotating the token."""
CHALLENGES: dict[str, str] = {"missing": REALM, "in the URL": IN_URL, "token only": TOKEN_ONLY}


def route_key(request: web.Request) -> tuple[str, str] | None:
    """The matched route's method and path pattern, or None when no route matched."""
    route = request.match_info.route
    if route.resource is None:
        return None
    return ("GET" if route.method == "HEAD" else route.method, route.resource.canonical)


def browser_websocket(request: web.Request) -> bool:
    """Whether this is a browser's WebSocket handshake to a route that signs it in itself."""
    upgrade = request.headers.get("Upgrade", "").strip().lower() == "websocket"
    marked = is_websocket_route(request.match_info.handler)
    return upgrade and "Origin" in request.headers and marked


def access(server: ServerSection) -> Middleware:
    """The middleware: refuses a request without a credential this server accepts."""

    def refuse(request: web.Request, reason: Reason) -> web.Response:
        client = request[REQUEST].client
        request.app[REFUSALS].record(reason, request.method, request.rel_url.path, client)
        answer = refusal(reason, server.session_idle_hours)
        challenge = CHALLENGES.get(reason, INVALID)
        return problem(request, answer.status, answer.detail, code=answer.code,
                       WWW_Authenticate=challenge)  # fmt: skip

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        url = request.rel_url
        if in_url(url.raw_path, url.raw_query_string):
            return refuse(request, "in the URL")
        key = route_key(request)
        if key in OPEN_ROUTES:
            return await handler(request)
        value = bearer(request.headers)
        if value is None:
            if browser_websocket(request):
                return await handler(request)
            return refuse(request, "missing")
        verdict = request.app[SESSIONS].check(value)
        if verdict.kind == "unknown" or verdict.kind == "expired":
            return refuse(request, verdict.kind)
        request[REQUEST].auth = verdict.label
        if key in ACCESS_TOKEN_ONLY and verdict.kind != "token":
            return refuse(request, "token only")
        return await handler(request)

    return middleware
