"""Step 1, request_id: a random id for each request, in its log context and its X-Request-Id header.

What it protects against: a client choosing its own id, to forge or hide log lines under another
request's id. Each request gets 128 random bits, as 32 hex digits. An incoming X-Request-Id is
kept only from a trusted proxy, so one request's id runs from the proxy's logs through these, and
only when it is short and plain (letters, digits, dots, hyphens and underscores), so it can't
break a log line. The header goes on every response, through the response-prepare hook, so it
reaches refusals, WebSocket handshakes and errors too.
"""

import re
import secrets

from aiohttp import web
from aiohttp.typedefs import Handler, Middleware

from horkos.config import ServerSection
from horkos.logs import event, log_context, one_line
from horkos.server.context import REQUEST, RequestFacts
from horkos.server.middleware.proxy import Trust

HEADER = "X-Request-Id"
PLAIN_ID = re.compile(r"[A-Za-z0-9._-]{1,128}")


def new_request_id() -> str:
    """128 random bits as 32 lowercase hex digits."""
    return secrets.token_hex(16)


def request_id(server: ServerSection) -> Middleware:
    """The middleware: gives the request its id and its RequestFacts."""
    trust = Trust.of(server)

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        given = request.headers.get(HEADER, "")
        trusted = trust.trusts(request) and PLAIN_ID.fullmatch(given) is not None
        facts = RequestFacts(given if trusted else new_request_id())
        request[REQUEST] = facts
        with log_context(request_id=facts.request_id):
            # Never the query string: it can carry a token.
            method, path = one_line(request.method), one_line(request.rel_url.path)
            event("request.started", f"{method} {path} arrived.", method=method, path=path)
            return await handler(request)

    return middleware


async def add_request_id(request: web.Request, response: web.StreamResponse) -> None:
    """The response-prepare hook: X-Request-Id on every response."""
    if (facts := request.get(REQUEST)) is not None:
        response.headers[HEADER] = facts.request_id
