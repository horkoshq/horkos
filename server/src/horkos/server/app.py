"""create_app(): the room server's app, built and nothing else: no I/O, no listening.

It puts the context, the credentials (Sessions), the refusal log and the WebSocket registry on the
app, runs the middleware chain in its fixed order, adds the routes, ends every browser session
when the server stops, and closes the ledger at cleanup, after requests in progress end. With
backups.automatic.enabled, and a state folder, it runs the automatic backups' scheduler too
(horkos.backups.automatic.scheduler), so tests that build apps with it off see no task. Tests
build apps freely, around any context and Sessions, and add test-only routes before they start one.
"""

from aiohttp import web

from horkos.access import RefusalLog, Sessions
from horkos.backups.automatic import install, job_for
from horkos.repos import RepoRegistry
from horkos.server.context import (
    CONTEXT,
    REFUSALS,
    SESSIONS,
    WEBSOCKETS,
    ServerContext,
    WebSockets,
)
from horkos.server.file_upload import UPLOAD
from horkos.server.middleware.access import access
from horkos.server.middleware.errors import errors
from horkos.server.middleware.host_check import host_check
from horkos.server.middleware.limits import limits
from horkos.server.middleware.origin_check import origin_check
from horkos.server.middleware.proxy import proxy
from horkos.server.middleware.request_id import add_request_id, request_id
from horkos.server.middleware.security_headers import add_security_headers
from horkos.server.repo_routes import REPOS
from horkos.server.routes import add_routes


def create_app(context: ServerContext, sessions: Sessions) -> web.Application:
    """The app for `context`, accepting the credentials in `sessions`. Every request passes
    request_id, proxy, host_check, origin_check, access and limits, in that order, then the route
    inside errors; every response gets its request id and the security headers as it is
    prepared. Only the upload route, named files.upload, takes bodies up to files.max_bytes."""
    server = context.config.config.server
    app = web.Application(
        middlewares=[
            request_id(server),
            proxy(server),
            host_check(server),
            origin_check(server),
            access(server),
            limits(server, {UPLOAD: context.config.config.files.max_bytes}),
            errors,
        ],
        client_max_size=server.max_request_bytes,
    )
    app[CONTEXT] = context
    app[SESSIONS] = sessions
    app[REFUSALS] = RefusalLog()
    app[WEBSOCKETS] = WebSockets()
    app[REPOS] = RepoRegistry.from_config(context.config)
    app.on_response_prepare.append(add_request_id)
    app.on_response_prepare.append(add_security_headers)
    app.on_shutdown.append(_close_websockets)
    app.on_shutdown.append(_end_sessions)
    app.on_cleanup.append(_close_ledger)
    add_routes(app)
    if context.state is not None and context.config.config.backups.automatic.enabled:
        job = job_for(context.config, context.state, context.ledger.path)
        install(app, job, server.shutdown_timeout)
    return app


async def _close_websockets(app: web.Application) -> None:
    await app[WEBSOCKETS].close_all()


async def _end_sessions(app: web.Application) -> None:
    app[SESSIONS].end_all("stopped")


async def _close_ledger(app: web.Application) -> None:
    ledger = app[CONTEXT].ledger
    if not ledger.closed:
        ledger.close()
