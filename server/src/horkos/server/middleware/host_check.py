"""Step 3, host_check: the Host must be one of the server's own names, or an allowed one.

What it protects against: DNS rebinding. A hostile page can point its own domain at 127.0.0.1
and make the operator's browser send requests here as same-origin ones, but the browser still sends
the hostile domain as Host. So only these pass: the listener's own names with its port
(127.0.0.1:port, localhost:port and [::1]:port), localhost on the Unix socket, and the names in
server.allowed_hosts, such as your proxy's public one. A name there with no port matches it on any
port. Behind a trusted proxy, the Host the proxy sent and its X-Forwarded-Host must both pass: a
page can set X-Forwarded-Host on a same-origin request, and a rebound one is same-origin. Anything
else gets 421 Misdirected Request, which RFC 9110 gives for a request this server isn't
configured to answer. Names are compared without case; ports exactly.
Sources, checked 12 Dec 2026: https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.20 and
https://github.com/nccgroup/singularity/wiki/Preventing-DNS-Rebinding-Attacks
"""

from typing import cast

from aiohttp import hdrs, web
from aiohttp.typedefs import Handler, Middleware

from horkos.config import ServerSection
from horkos.server.middleware.proxy import on_socket
from horkos.server.problems import problem

OWN_NAMES = ("127.0.0.1", "localhost", "[::1]")
"""The loopback names the server answers to on its TCP port."""


def split_host(host: str) -> tuple[str, int | None]:
    """A Host value as its lowercase name and its port, or None for no port or a bad one."""
    host = host.strip().lower()
    name, _, port = host.rpartition(":") if host.rfind(":") > host.rfind("]") else (host, "", "")
    if not port:
        return host, None
    return (name, int(port)) if port.isdigit() and len(port) <= 5 else (host, -1)


def _listener_port(request: web.BaseRequest) -> int | None:
    transport = request.transport
    name = transport.get_extra_info("sockname") if transport is not None else None
    return int(cast(tuple[str, int], name)[1]) if isinstance(name, tuple) else None


def host_check(server: ServerSection) -> Middleware:
    """The middleware: refuses with 421 a Host the server doesn't answer to."""
    allowed = [split_host(each) for each in server.allowed_hosts]

    def answers(request: web.BaseRequest, host: str) -> bool:
        name, port = split_host(host)
        if any(name == each and want in (None, port) for each, want in allowed):
            return True
        if on_socket(request):
            return (name, port) == ("localhost", None)
        return name in OWN_NAMES and port is not None and port == _listener_port(request)

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        sent = request.headers.get(hdrs.HOST, request.host)  # Before any X-Forwarded-Host.
        if not (answers(request, request.host) and answers(request, sent)):
            return problem(request, 421)
        return await handler(request)

    return middleware
