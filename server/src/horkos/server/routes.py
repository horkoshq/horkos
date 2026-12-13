"""The route table: every route the room server serves, added in one place.

Later units add theirs to add_routes, so the whole surface of the server reads in one file. Only
/healthz is here now. It says whether the server is serving and its ledger is open, for the desktop
app, a service manager and your proxy, and nothing else: no version, no paths.
"""

from aiohttp import web

from horkos.server.context import CONTEXT
from horkos.server.problems import problem

HEALTH = "/healthz"


async def healthz(request: web.Request) -> web.Response:
    """200 with {"status": "ok"} while the ledger is open; 503 with a problem detail when not."""
    if request.app[CONTEXT].ledger.closed:
        return problem(request, 503, "The room's ledger is closed, so the server can't serve.")
    return web.json_response({"status": "ok"})


def add_routes(app: web.Application) -> None:
    """Add every route to `app`. GET routes answer HEAD too."""
    app.router.add_get(HEALTH, healthz)
