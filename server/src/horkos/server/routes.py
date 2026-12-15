"""The route table: every route the room server serves, added in one place.

Later units add theirs to add_routes, so the whole surface of the server reads in one file:

    GET    /healthz                 open        whether the server serves and its ledger is open
    GET    /sign-in, /sign-in.js    open        the sign-in page (horkos.server.auth_routes)
    POST   /api/auth/sign-in-codes  token only  a one-time sign-in code, for horkos open
    POST   /api/auth/session        a code      a browser session for a sign-in code
    GET    /api/auth/session        either      which credential this is, and the session count
    DELETE /api/auth/session        a session   sign out
    POST   /api/auth/token/rotate   token only  a new token, every session ended
    GET    /api/repos               either      every repo and its checks (repo_routes)
    GET    /api/rooms               either      the rooms, by status (room_routes)
    POST   /api/rooms               either      open a room; Idempotency-Key makes a retry safe
    GET    /api/rooms/{room}        either      one room, with its ETag
    GET    /api/rooms/{room}/history  either    a room's events, newest first, a page at a time
    PATCH  /api/rooms/{room}        either      rename a room; If-Match refuses a stale change
    POST   /api/rooms/{room}/pause  either      pause a room, with an optional reason
    POST   /api/rooms/{room}/resume either      resume a room, with an optional reason
    POST   /api/rooms/{room}/end    either      end a room for good, with a reason by default
    GET    /api/rooms/{room}/threads                  either  a room's threads (thread_routes)
    POST   /api/rooms/{room}/threads                  either  open a thread; Idempotency-Key
    GET    /api/rooms/{room}/threads/{thread}         either  one thread, with its ETag
    GET    /api/rooms/{room}/threads/{thread}/history either  its lifecycle, newest first
    PATCH  /api/rooms/{room}/threads/{thread}         either  rename it; If-Match
    POST   /api/rooms/{room}/threads/{thread}/tags    either  add and remove tags; If-Match
    POST   /api/rooms/{room}/threads/{thread}/complete  either  complete it, with a reason
    POST   /api/rooms/{room}/threads/{thread}/reopen  either  reopen it, with a reason
    GET    /api/rooms/{room}/threads/{thread}/messages  either  its messages (message_routes)
    POST   /api/rooms/{room}/threads/{thread}/messages  either  post one; Idempotency-Key
    GET    /api/messages/{message}                    either  one message by id or number
    POST   /api/rooms/{room}/files?name=   either  upload a file (file_upload); Idempotency-Key
    GET    /api/rooms/{room}/files         either  a room's files, newest first, usage and quota
    GET    /api/files/{file}               either  one file's record by id or number (file_routes)
    GET    /api/files/{file}/content       either  its bytes, always as a sandboxed download

Who may call each is the access step's rule (horkos.server.middleware.access): every route not in
its OPEN_ROUTES needs the access token or a session. Only the upload takes a body over
server.max_request_bytes (horkos.server.middleware.limits). /healthz is for the desktop app, a
service manager and your proxy, and says nothing else: no version, no paths.
"""

from aiohttp import web

from horkos.server.auth_routes import add_auth_routes
from horkos.server.context import CONTEXT
from horkos.server.file_routes import add_file_routes
from horkos.server.message_routes import add_message_routes
from horkos.server.problems import problem
from horkos.server.repo_routes import add_repo_routes
from horkos.server.room_routes import add_room_routes
from horkos.server.thread_routes import add_thread_routes

HEALTH = "/healthz"


async def healthz(request: web.Request) -> web.Response:
    """200 with {"status": "ok"} while the ledger is open; 503 with a problem detail when not."""
    if request.app[CONTEXT].ledger.closed:
        return problem(request, 503, "The room's ledger is closed, so the server can't serve.")
    return web.json_response({"status": "ok"})


def add_routes(app: web.Application) -> None:
    """Add every route to `app`. GET routes answer HEAD too."""
    app.router.add_get(HEALTH, healthz)
    add_auth_routes(app)
    add_repo_routes(app)
    add_room_routes(app)
    add_thread_routes(app)
    add_message_routes(app)
    add_file_routes(app)
