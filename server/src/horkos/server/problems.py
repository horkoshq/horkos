"""Problem details (RFC 9457): the one shape of every error response.

An error is `application/problem+json` with type, title, status and detail, plus the request id
as an extension member, so an operator can find the matching log line. The type is about:blank,
the RFC's default for errors that mean no more than their status, and the title is then the
status's own phrase, as the RFC asks. The detail is written here or by the route, never taken from
an exception: an exception's text can hold paths, versions or input, and a response must never.
Source: https://www.rfc-editor.org/rfc/rfc9457.html, checked 12 Dec 2026.
"""

import json
from http import HTTPStatus

from aiohttp import web

from horkos.server.context import REQUEST

MEDIA_TYPE = "application/problem+json"

DETAILS = {
    400: "The request isn't one this server can read.",
    403: "This request isn't allowed from where it came from.",
    404: "There's nothing at this address.",
    405: "This address doesn't take that method.",
    413: "The request body is larger than this server takes.",
    421: "This server doesn't answer to that host name.",
    500: "Something went wrong on the server.",
    503: "The server isn't ready to serve requests.",
}
"""The detail for each status when the code that refuses gives none."""


def problem(
    request: web.BaseRequest, status: int, detail: str | None = None, **headers: str
) -> web.Response:
    """A problem detail response for `status`, with `detail` or the status's standard one, and
    the request's id. `headers` adds headers such as Allow, written with underscores."""
    phrase = HTTPStatus(status).phrase
    facts = request.get(REQUEST)
    body: dict[str, object] = {
        "type": "about:blank",
        "title": phrase,
        "status": status,
        "detail": detail or DETAILS.get(status, phrase + "."),
    }
    if facts is not None:
        body["request_id"] = facts.request_id
    return web.Response(
        status=status,
        text=json.dumps(body, ensure_ascii=True),
        content_type=MEDIA_TYPE,
        headers={name.replace("_", "-"): value for name, value in headers.items()},
    )
