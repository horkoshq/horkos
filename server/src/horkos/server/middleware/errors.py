"""Step 7, errors: every error is a problem detail, and nothing internal leaves the server.

What it protects against: leaks. An error page that echoes an exception can show file paths,
versions, configuration or a client's own input back to a page that reads it. So every HTTP error,
404 and 405 included, becomes an RFC 9457 problem detail whose text is written in problems.py,
never taken from the exception. Any other exception becomes a 500 that says "Something went wrong
on the server." with the request id; its traceback goes to the log only, under that id.
"""

import logging

from aiohttp import web
from aiohttp.typedefs import Handler

from horkos.server.problems import problem

LOG = logging.getLogger("horkos.server")


@web.middleware
async def errors(request: web.Request, handler: Handler) -> web.StreamResponse:
    """The middleware: turns every error the route or aiohttp raises into a problem detail."""
    try:
        return await handler(request)
    except web.HTTPException as error:
        if error.status < 400:
            raise  # A redirect, or a response a route raised on purpose.
        allow = {"Allow": error.headers["Allow"]} if "Allow" in error.headers else {}
        return problem(request, error.status, **allow)
    except Exception:  # CancelledError isn't one: a cancelled request stays cancelled.
        LOG.exception("A request failed")
        return problem(request, 500)
