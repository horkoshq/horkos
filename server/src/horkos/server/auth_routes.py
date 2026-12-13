"""The /api/auth routes and the sign-in page: how the CLI makes sign-in codes, how a browser turns
one into a session, signs out, and how the token is rotated.

    GET    /sign-in, /sign-in.js   open        the sign-in page and its script
    POST   /api/auth/sign-in-codes  token only  {"code": ..., "expires_in": 60}
    POST   /api/auth/session        a code      {"session": ..., "idle_hours": 12}; the code is
                                                spent either way
    GET    /api/auth/session        either      {"via": "token" or "session"}, and the session
                                                count for the token only
    DELETE /api/auth/session        a session   signs that session out: 204
    POST   /api/auth/token/rotate   token only  a new token, every session ended: 204

The access step (horkos.server.middleware.access) decides who may call each; these only do the
work. No route logs a value, and no response but the two that hand one out holds one. The page's
two files are package data, read once and served with web.Response and the full security headers:
they pass the Content-Security-Policy as it is, with no inline script or style, so extend_csp()
isn't called. Source, checked 13 Dec 2026: https://docs.aiohttp.org/en/stable/web_reference.html
"""

from importlib.resources import files
from typing import cast

from aiohttp import web
from aiohttp.typedefs import Handler

from horkos.access import CODE_SECONDS, bearer
from horkos.server.context import CONTEXT, REQUEST, SESSIONS
from horkos.server.problems import problem

SIGN_IN, SIGN_IN_JS = "/sign-in", "/sign-in.js"
CODES, SESSION, ROTATE = "/api/auth/sign-in-codes", "/api/auth/session", "/api/auth/token/rotate"
STALE = ("This sign-in link was already used or is more than a minute old. Run horkos open "
         "again.")  # fmt: skip
PAGES = files("horkos.server") / "pages"


def page(name: str, content_type: str) -> Handler:
    """A handler that serves the packaged file `name`, read once, now."""
    body = (PAGES / name).read_bytes()

    async def handler(request: web.Request) -> web.Response:
        return web.Response(body=body, content_type=content_type, charset="utf-8")

    return handler


async def make_code(request: web.Request) -> web.Response:
    code = request.app[SESSIONS].issue_code()
    return web.json_response({"code": code, "expires_in": CODE_SECONDS})


async def start_session(request: web.Request) -> web.Response:
    """A session for the sign-in code in the body, which is spent whether or not it was valid."""
    try:
        body: object = await request.json()
    except (ValueError, UnicodeDecodeError):
        body = None
    fields = cast(dict[str, object], body) if isinstance(body, dict) else {}
    code = fields.get("code")
    if not isinstance(code, str):
        return problem(request, 400, "The request needs a sign-in code: run horkos open again.")
    session = request.app[SESSIONS].start_session(code)
    if session is None:
        return problem(request, 400, STALE, code="auth.code-invalid")
    idle = request.app[CONTEXT].config.config.server.session_idle_hours
    return web.json_response({"session": session, "idle_hours": idle})


async def who(request: web.Request) -> web.Response:
    """Which credential this request used, and, for the token, how many sessions are open."""
    if request[REQUEST].auth == "token":
        return web.json_response({"via": "token", "sessions": len(request.app[SESSIONS])})
    return web.json_response({"via": "session"})


async def sign_out(request: web.Request) -> web.Response:
    sessions = request.app[SESSIONS]
    verdict = sessions.check(bearer(request.headers) or "")
    if verdict.kind != "session":
        return problem(request, 400, "Signing out ends a browser session, and the access token "
                       "isn't one. To replace the token, run horkos token rotate.")  # fmt: skip
    sessions.end_session(verdict.key)
    return web.Response(status=204)


async def rotate(request: web.Request) -> web.Response:
    """A new token in the token file, every session ended. A token file that can't be written
    raises CantWriteToken: the old token stays, and the client gets a 500 with the error id."""
    request.app[SESSIONS].rotate()
    return web.Response(status=204)


def add_auth_routes(app: web.Application) -> None:
    """Add the sign-in page and the /api/auth routes to `app`."""
    app.router.add_get(SIGN_IN, page("sign-in.html", "text/html"))
    app.router.add_get(SIGN_IN_JS, page("sign-in.js", "text/javascript"))
    app.router.add_post(CODES, make_code)
    app.router.add_post(SESSION, start_session)
    app.router.add_get(SESSION, who)
    app.router.add_delete(SESSION, sign_out)
    app.router.add_post(ROTATE, rotate)
