"""The access log: one request.completed record per response, chosen field by field.

What is logged is never copied from a request whole. The record holds the method, the path
without its query string, the status, the duration, the client address as the proxy middleware
worked it out, which credential acted ("token", "session:<8 hex>" or "none", never its value),
and the request id in its context. Headers, bodies, query strings, cookies and
tokens are never logged: a query string or a header can carry a token, and a log file outlives
the request. A traceback goes to the log only, never to a response. The pipeline itself is
horkos.logs.
"""

import logging

from aiohttp import web
from aiohttp.abc import AbstractAccessLogger

from horkos.logs import event, log_context, one_line
from horkos.server.context import REQUEST

ACCESS = logging.getLogger("horkos.access")
"""The access log's logger, for aiohttp's AppRunner: request.completed is written under it."""


class AccessLogger(AbstractAccessLogger):
    """One record per request, with the fields above and nothing else. aiohttp calls it once the
    response is sent, with the request as it arrived."""

    def log(self, request: web.BaseRequest, response: web.StreamResponse, time: float) -> None:
        facts = request.get(REQUEST)
        method, path = one_line(request.method), one_line(request.rel_url.path)
        status = response.status
        took = round(time * 1000, 1)
        with log_context(request_id=facts.request_id if facts else None):
            event(
                "request.completed",
                f"{method} {path} answered {status} in {took} ms.",
                method=method,
                path=path,
                status=status,
                duration_ms=took,
                client=facts.client if facts else "",
                auth=facts.auth if facts else "none",
            )
