"""Step 6, limits: no request body larger than server.max_request_bytes, 1 MiB by default.

What it protects against: a client exhausting the server's memory with one huge body. A request
whose Content-Length is over the limit is refused with 413 before anything reads it. A body with
no length, sent in chunks, is held to the same limit by aiohttp's client_max_size, which create_app
sets: reading past it raises HTTPRequestEntityTooLarge, which the errors step turns into the same
413. Uploads will get a limit of their own (P1.3-2).
Source, checked 12 Dec 2026: https://docs.aiohttp.org/en/stable/web_reference.html#aiohttp.web.Application
"""

from aiohttp import web
from aiohttp.typedefs import Handler, Middleware

from horkos.config import ServerSection
from horkos.server.problems import problem


def limits(server: ServerSection) -> Middleware:
    """The middleware: refuses with 413 a body declared larger than the limit."""
    largest = server.max_request_bytes

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        length = request.content_length
        if length is not None and length > largest:
            return problem(request, 413)
        return await handler(request)

    return middleware
