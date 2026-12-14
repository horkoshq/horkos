"""Step 8, errors: every error is a problem detail, and nothing internal leaves the server.

What it protects against: leaks. An error page that echoes an exception can show file paths,
versions, configuration or a client's own input back to a page that reads it. So every HTTP error,
404 and 405 included, becomes an RFC 9457 problem detail whose text is written in problems.py,
never taken from the exception. Any other exception becomes a 500 that says "Something went wrong
on the server." with the request id and an error id; it's logged once, here, as request.failed,
its traceback in the log only, under that error id.
"""

from aiohttp import web
from aiohttp.typedefs import Handler

from horkos.logs import log_error, one_line
from horkos.server.problems import problem


@web.middleware
async def errors(request: web.Request, handler: Handler) -> web.StreamResponse:
    """The middleware: turns every error the route or aiohttp raises into a problem detail."""
    try:
        return await handler(request)
    except web.HTTPException as error:
        if error.status < 400:
            raise  # A redirect, or a response a route raised on purpose.
        if "Allow" in error.headers:
            return problem(request, error.status, Allow=error.headers["Allow"])
        return problem(request, error.status)
    except Exception as error:  # CancelledError isn't one: a cancelled request stays cancelled.
        method, path = one_line(request.method), one_line(request.rel_url.path)
        error_id = log_error(
            error,
            event="request.failed",
            affected=f"the request {method} {path}",
            action="answered 500 with the error id; the server goes on",
            method=method,
            path=path,
        )
        return problem(request, 500, error_id=error_id)
