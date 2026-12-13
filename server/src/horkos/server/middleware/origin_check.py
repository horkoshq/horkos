"""Step 4, origin_check: state changes and WebSockets only from the server's own pages.

What it protects against: cross-site request forgery and cross-site WebSocket hijacking, where a
page on another site makes the operator's browser send a POST, or open a WebSocket, to the room.
Browsers send Origin on every POST, PUT, PATCH and DELETE, same-origin ones included, and on
every WebSocket handshake, and modern ones send Sec-Fetch-Site; no page script can set either.
So for those methods and for every upgrade, an Origin, when there is one, must be the server's own
(its scheme and the Host that host_check passed) or one in server.allowed_origins, and
Sec-Fetch-Site: cross-site is refused unless the Origin is one the operator allowed, since a page
can't fake its Origin. Refusals are 403 problem details. A request with neither header isn't
from a browser page, such as the CLI's or a script's, and passes: the access step, next, holds
those to the access token. The server never sends CORS headers, so no other site can read its
responses.
Sources, checked 12 Dec 2026: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Origin
and https://web.dev/articles/fetch-metadata
"""

from aiohttp import web
from aiohttp.typedefs import Handler, Middleware

from horkos.config import ServerSection
from horkos.server.problems import problem

STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_PORTS = {"http": "80", "https": "443"}


def same_origin(origin: str) -> str:
    """`origin` as browsers send it: lowercase, without the scheme's default port."""
    origin = origin.strip().lower()
    scheme, _, rest = origin.partition("://")
    port = DEFAULT_PORTS.get(scheme)
    return f"{scheme}://{rest.removesuffix(f':{port}')}" if port else origin


def guarded(request: web.BaseRequest) -> bool:
    """Whether the request changes state or opens a WebSocket."""
    upgrade = request.headers.get("Upgrade", "").lower() == "websocket"
    return upgrade or request.method in STATE_CHANGING


def origin_check(server: ServerSection) -> Middleware:
    """The middleware: refuses with 403 a state change or an upgrade from another site."""
    allowed = {same_origin(each) for each in server.allowed_origins}

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        if guarded(request):
            origin = request.headers.get("Origin")
            seen = same_origin(origin) if origin is not None else None
            own = same_origin(f"{request.scheme}://{request.host}")
            cross_site = request.headers.get("Sec-Fetch-Site", "").strip().lower() == "cross-site"
            if (seen is not None and seen not in {own, *allowed}) or (
                cross_site and seen not in allowed
            ):
                return problem(request, 403)
        return await handler(request)

    return middleware
