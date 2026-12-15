"""Step 6, limits: no request body larger than server.max_request_bytes, 1 MiB by default, except
on a route given a limit of its own.

What it protects against: a client exhausting the server's memory with one huge body. A request
whose Content-Length is over the limit is refused with 413 before anything reads it. A body with
no length, sent in chunks, is held to the same limit by aiohttp's client_max_size, which create_app
sets: reading past it raises HTTPRequestEntityTooLarge, which the errors step turns into the same
413. aiohttp applies client_max_size in read(), text(), json() and post() only, never to
request.content, the stream a route reads itself.

A route with a limit of its own is named in `larger` by its route name (request.match_info.route
.name), with that limit: create_app gives the upload route, files.upload, files.max_bytes. Such a
route isn't held to max_request_bytes here. It reads only request.content, so client_max_size
never applies to it either, and it holds the body to its own limit itself: it refuses a length
over it with its own code, in its own order of checks, before it reads a byte, and stops at the
first byte past it (horkos.server.file_upload). Every other route keeps the 1 MiB limit.
Sources, checked 15 Dec 2026: https://docs.aiohttp.org/en/stable/web_reference.html
(BaseRequest.read and post, client_max_size, Route.name) and aiohttp 3.14.5's web_request.py,
where read() alone checks client_max_size, and post() checks it on the form.
"""

from collections.abc import Mapping

from aiohttp import web
from aiohttp.typedefs import Handler, Middleware

from horkos.config import ServerSection
from horkos.server.problems import problem


def limits(server: ServerSection, larger: Mapping[str, int] | None = None) -> Middleware:
    """The middleware: refuses with 413 a body declared larger than the limit, and leaves a route
    named in `larger` to hold its body to its own limit."""
    largest, own = server.max_request_bytes, frozenset(larger or {})

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        if request.match_info.route.name in own:
            return await handler(request)
        length = request.content_length
        if length is not None and length > largest:
            return problem(request, 413)
        return await handler(request)

    return middleware
