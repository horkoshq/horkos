"""The room server: the HTTP server that the web app, the desktop app and the CLI talk to.

It listens on this machine only, on a loopback port or a Unix socket, and refuses any other bind
until remote access is decided (P4.14). Every call proves it comes from the operator with the access
token the server writes at each start, or a browser session made from it (ADR-0009). To reach it
from elsewhere, people put it behind their own proxy, which owns TLS and logins: see
docs/guides/behind-a-proxy.md, and docs/adr/0007-room-server-security-model.md for the model.

A request's path through the server, in order:

1. request_id: a random id, in the logs and the X-Request-Id header.
2. proxy: the client's address, scheme and host, from forwarded headers only when a trusted proxy
   sent them.
3. host_check: a Host the server doesn't answer to gets 421, which stops DNS rebinding.
4. origin_check: a state change or WebSocket from another site gets 403.
5. access: every request but the four open ones needs the access token or a browser session, as
   Authorization: Bearer; without one it gets 401 (horkos.access, ADR-0009).
6. limits: a body over server.max_request_bytes gets 413.
7. security_headers: CSP, nosniff, no-referrer, COOP, CORP, Permissions-Policy, no-store and,
   over TLS, HSTS on every response, and no Server header. It runs as each response is prepared,
   so it reaches the refusals above too; so does the X-Request-Id header.
8. errors, around the route: every error becomes a problem detail, with nothing internal in it.

Then the access log writes one line for the request. Import from this package, never from its
modules.
"""

from horkos.server.app import create_app
from horkos.server.context import ServeError, ServerContext
from horkos.server.lifecycle import ServeOptions, run_server

__all__ = ["ServeError", "ServeOptions", "ServerContext", "create_app", "run_server"]
