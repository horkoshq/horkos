"""Problem details (RFC 9457): the one shape of every error response.

An error is `application/problem+json` with type, title, status and detail, plus extension
members: its code from the error catalogue, the request id and, for a 500, the error id, so an
operator can find the matching record with `horkos logs --error <id>`. The type is about:blank,
the RFC's default for errors that mean no more than their status, and the title is then the
status's own phrase, as the RFC asks. The detail is written here or by the route, never taken from
an exception: an exception's text can hold paths, versions or input, and a response must never.
Source: https://www.rfc-editor.org/rfc/rfc9457.html, checked 12 Dec 2026.
"""

import json
from collections.abc import Mapping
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

CODES = {
    400: "request.bad",
    403: "request.refused-origin",
    404: "request.not-found",
    405: "request.method-not-allowed",
    413: "request.too-large",
    421: "request.wrong-host",
    500: "internal.unexpected",
    503: "server.not-ready",
}
"""The catalogue code each status carries (horkos.errors), as the `code` extension member."""


def problem(
    request: web.BaseRequest,
    status: int,
    detail: str | None = None,
    *,
    error_id: str = "",
    code: str = "",
    extra: Mapping[str, object] | None = None,
    **headers: str,
) -> web.Response:
    """A problem detail response for `status`, with `detail` or the status's standard one, its
    catalogue code (`code`, or the status's), the request's id and, for a logged error, the
    error's id for `horkos logs --error`. `extra` adds extension members, such as a refusal's
    fix or a room's current revision: written by Horkos, never taken from input. `headers` adds
    headers such as Allow, written with underscores: WWW_Authenticate is WWW-Authenticate."""
    phrase = HTTPStatus(status).phrase
    facts = request.get(REQUEST)
    body: dict[str, object] = {
        "type": "about:blank",
        "title": phrase,
        "status": status,
        "detail": detail or DETAILS.get(status, phrase + "."),
        "code": code or CODES.get(status, "request.bad" if status < 500 else "internal.unexpected"),
    }
    if facts is not None:
        body["request_id"] = facts.request_id
    if error_id:
        body["error_id"] = error_id
    body |= {name: value for name, value in (extra or {}).items() if name not in body}
    return web.Response(
        status=status,
        text=json.dumps(body, ensure_ascii=True),
        content_type=MEDIA_TYPE,
        headers={name.replace("_", "-"): value for name, value in headers.items()},
    )
