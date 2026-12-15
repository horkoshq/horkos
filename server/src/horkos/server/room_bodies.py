"""The rooms API's requests as frozen models, and how each part of a request is read.

A body is a JSON object with known keys only, each of its type, or it's refused with 400
request.bad, naming what's wrong: never the value. An empty body reads as {}. Text rules are
decide's to check (422), not these. The body is read as bytes and decoded as UTF-8, whatever
charset the request names: aiohttp's request.json() decodes with the request's charset, and an
unknown one raises LookupError.

- Idempotency-Key, on POST /api/rooms only: 1 to 64 visible ASCII characters. Its name and its
  behaviour on a retry come from draft-ietf-httpapi-idempotency-key-header, an Internet-Draft,
  not an RFC: revision -09, 21 Nov 2026.
- If-Match (RFC 9110, section 13.1.1): "*", or a list of entity tags. It's compared strongly,
  so a weak tag W/"..." never matches, and nor does a tag that isn't a revision.
Sources, checked 14 Dec 2026: https://www.rfc-editor.org/rfc/rfc9110.html,
https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/ and
https://docs.aiohttp.org/en/stable/web_reference.html
"""

import json
import re
from dataclasses import dataclass, fields
from typing import Any, cast

from aiohttp import web

from horkos.rooms.actions import Change, End, Pause, Rename, Resume
from horkos.rooms.history import MAX_LIMIT
from horkos.rooms.model import STATUS_ORDER, Status

KEY_SHAPE = re.compile(r"[\x21-\x7e]{1,64}")
TAG = re.compile(r'(W/)?"([\x21\x23-\x7e]*)"')
NUMBER = re.compile(r"[1-9][0-9]{0,18}")
CHANGES: dict[str, type[Change]] = {"pause": Pause, "resume": Resume, "end": End}


class BadRequestError(Exception):
    """A request the rooms API can't read: 400 request.bad, with `detail`."""

    code = "request.bad"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


@dataclass(frozen=True, slots=True)
class CreateBody:
    title: str | None = None
    paused: bool = False


@dataclass(frozen=True, slots=True)
class RenameBody:
    title: str


@dataclass(frozen=True, slots=True)
class ReasonBody:
    reason: str | None = None


TYPES: dict[str, tuple[type, ...]] = {"title": (str,), "paused": (bool,), "reason": (str,)}


async def read_body[T: (CreateBody, RenameBody, ReasonBody)](
    request: web.Request, model: type[T]
) -> T:
    """The body as `model`: each key of its type in TYPES, or None where its default is."""
    raw = await request.read()
    try:
        data: object = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except ValueError:  # JSONDecodeError and UnicodeDecodeError are both ValueErrors.
        raise BadRequestError("The body isn't JSON in UTF-8.") from None
    if not isinstance(data, dict):
        raise BadRequestError("The body must be a JSON object.")
    found = cast(dict[str, Any], data)
    known = {each.name: each for each in fields(model)}
    if unknown := sorted(set(found) - set(known), key=str):
        shown = ", ".join(name[:40] for name in unknown[:3])
        raise BadRequestError(f"The body has a key this route doesn't take: {shown}.")
    for name, value in found.items():
        nullable = known[name].default is None
        if not (isinstance(value, TYPES[name]) or (value is None and nullable)):
            raise BadRequestError(f"The body's {name} must be {_type_words(name, nullable)}.")
    try:
        return model(**found)
    except TypeError:
        missing = [name for name in known if name not in found]
        raise BadRequestError(f"The body needs {', '.join(missing)}.") from None


def _type_words(name: str, nullable: bool) -> str:
    words = "true or false" if TYPES[name] == (bool,) else "text"
    return f"{words} or null" if nullable else words


def idempotency_key(request: web.Request) -> str | None:
    """The Idempotency-Key header, when sent, or BadRequestError when it isn't 1 to 64 visible ASCII
    characters."""
    value = request.headers.get("Idempotency-Key")
    if value is not None and KEY_SHAPE.fullmatch(value) is None:
        raise BadRequestError("Idempotency-Key must be 1 to 64 visible ASCII characters.")
    return value


def if_match(request: web.Request) -> tuple[int, ...] | None:
    """The revisions If-Match accepts: None when it isn't sent or is *, else the revision of each
    strong tag that holds one. BadRequestError when it isn't a list of entity tags."""
    value = request.headers.get("If-Match")
    if value is None or value.strip() == "*":
        return None
    revisions: list[int] = []
    for part in value.split(","):
        tag = TAG.fullmatch(part.strip())
        if tag is None:
            raise BadRequestError('If-Match must be * or entity tags, such as "418".')
        if tag.group(1) is None and NUMBER.fullmatch(tag.group(2)):
            revisions.append(int(tag.group(2)))
    return tuple(revisions)


def statuses(request: web.Request) -> tuple[Status, ...]:
    """The statuses ?status= asks for, every one when none is given."""
    asked = request.query.getall("status", [])
    if any(each not in Status.__members__.values() for each in asked):
        raise BadRequestError("status must be active, paused or ended.")
    return tuple(Status(each) for each in asked) if asked else STATUS_ORDER


def page_query(request: web.Request) -> tuple[int, int | None]:
    """?limit= (1 to 200, 50 by default) and ?before=, a seq, for a room's history."""
    limit, before = request.query.get("limit", "50"), request.query.get("before")
    if NUMBER.fullmatch(limit) is None or not 1 <= int(limit) <= MAX_LIMIT:
        raise BadRequestError(f"limit must be a whole number from 1 to {MAX_LIMIT}.")
    if before is not None and NUMBER.fullmatch(before) is None:
        raise BadRequestError("before must be a seq: a whole number from 1.")
    return int(limit), int(before) if before is not None else None


async def read_change(
    request: web.Request, kind: str, room: str, who: dict[str, str]
) -> Rename | Change:
    """The change `kind` (rename, pause, resume or end) a request asks of `room`, by `who`."""
    match = if_match(request)
    if kind == "rename":
        title = (await read_body(request, RenameBody)).title
        return Rename(**who, room=room, if_match=match, title=title)
    reason = (await read_body(request, ReasonBody)).reason
    return CHANGES[kind](**who, room=room, if_match=match, reason=reason)
