"""Reading a request's JSON body, and BadRequestError: shared by the rooms' and the threads' bodies.

A body is a JSON object in UTF-8 with known keys only, or it's refused with 400 request.bad,
naming what's wrong: never the value. An empty body reads as {}. It's read as bytes and decoded as
UTF-8, whatever charset the request names: aiohttp's request.json() decodes with the request's
charset, and an unknown one raises LookupError.
Source, checked 14 Dec 2026: https://docs.aiohttp.org/en/stable/web_reference.html
"""

import json
from typing import Any, cast

from aiohttp import web


class BadRequestError(Exception):
    """A request the API can't read: 400 request.bad, with `detail`."""

    code = "request.bad"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


async def json_object(request: web.Request, known: set[str]) -> dict[str, Any]:
    """The body as a JSON object with no key outside `known`, or BadRequestError."""
    raw = await request.read()
    try:
        data: object = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except ValueError:  # JSONDecodeError and UnicodeDecodeError are both ValueErrors.
        raise BadRequestError("The body isn't JSON in UTF-8.") from None
    if not isinstance(data, dict):
        raise BadRequestError("The body must be a JSON object.")
    found = cast(dict[str, Any], data)
    if unknown := sorted(set(found) - known, key=str):
        shown = ", ".join(name[:40] for name in unknown[:3])
        raise BadRequestError(f"The body has a key this route doesn't take: {shown}.")
    return found
