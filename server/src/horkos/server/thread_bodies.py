"""The threads and messages API's requests: each body, and each part of a request, as it's read.

A body is a JSON object with known keys only, each of its type, or it's refused with 400
request.bad, naming what's wrong, never the value (horkos.server.request_bodies). Text rules,
tag shapes and given ids are decide's to check (422), not these. A tags body needs add or remove
with at least one tag, and no tag in both: those are 400 too, since no rule could make sense of
the request.

- Idempotency-Key, on POST /api/rooms/{room}/threads and POST .../messages: 1 to 64 visible
  ASCII characters, read as rooms read it. Its name and its retry behaviour come from
  draft-ietf-httpapi-idempotency-key-header, an Internet-Draft, not an RFC: revision -09, 21 Nov
  2026, still the latest on 15 Dec 2026. The draft says a key reused "with a different request
  payload" SHOULD get 422; Horkos answers 409, threads.key-reused and messages.key-reused, as
  rooms answer: the request conflicts with what the key already made. A post's `files` are part
  of its request, so a retry with other files is messages.key-reused.
- If-Match (RFC 9110, section 13.1.1): "*", or strong entity tags naming a thread's revision.
- `files`, on POST .../messages: a list of file references, F-1042, f-1042 or 1042, in the order
  sent; missing or [] attaches none. Ids only, never bytes, so the route keeps the server's body
  limit: uploading is its own request (horkos.server.file_upload).
Sources, checked 14 Dec 2026, the draft again 15 Dec 2026:
https://www.rfc-editor.org/rfc/rfc9110.html and
https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/
"""

from typing import Any, cast

from aiohttp import web

from horkos.server.request_bodies import BadRequestError, json_object
from horkos.threads.actions import CHANGES, Change, OpenThread, Post, RenameThread, TagThread
from horkos.threads.model import ThreadStatus

TEXT, LIST = "text", "a list of text"
KINDS = {"title": TEXT, "id": TEXT, "reason": TEXT, "text": TEXT, "tags": LIST, "add": LIST,
         "remove": LIST, "files": LIST}  # fmt: skip
__all__ = ["BadRequestError"]


def _texts(value: object) -> bool:
    """Whether `value` is a list of text."""
    return isinstance(value, list) and all(
        isinstance(each, str) for each in cast(list[object], value)
    )


async def body(request: web.Request, required: tuple[str, ...], optional: tuple[str, ...] = (),
               nullable: tuple[str, ...] = ()) -> dict[str, Any]:  # fmt: skip
    """The body's keys, each of its kind in KINDS; null only for those in `nullable`."""
    found = await json_object(request, {*required, *optional})
    for name, value in found.items():
        ok = isinstance(value, str) if KINDS[name] == TEXT else _texts(value)
        if not (ok or (value is None and name in nullable)):
            null = " or null" if name in nullable else ""
            raise BadRequestError(f"The body's {name} must be {KINDS[name]}{null}.")
    if missing := [name for name in required if found.get(name) is None]:
        raise BadRequestError(f"The body needs {', '.join(missing)}.")
    return found


async def read_open(request: web.Request, room: str, who: dict[str, str],
                    key: str | None) -> OpenThread:  # fmt: skip
    found = await body(request, ("title",), ("id", "tags"), ("id",))
    return OpenThread(**who, room=room, title=found["title"], id=found.get("id"),
                      tags=tuple(found.get("tags", ())), key=key)  # fmt: skip


async def read_post(request: web.Request, room: str, thread: str, who: dict[str, str],
                    key: str | None) -> Post:  # fmt: skip
    found = await body(request, ("text",), ("files",))
    return Post(**who, room=room, thread=thread, text=found["text"],
                files=tuple(found.get("files", ())), key=key)  # fmt: skip


type ThreadChange = RenameThread | TagThread | Change


async def read_change(request: web.Request, kind: str, on: dict[str, Any]) -> ThreadChange:
    """The change `kind` (rename, tags, complete or reopen) a request asks of a thread. `on` is
    who asks, the room, the thread and If-Match."""
    if kind == "rename":
        return RenameThread(**on, title=(await body(request, ("title",)))["title"])
    if kind == "tags":
        found = await body(request, (), ("add", "remove"))
        add, remove = tuple(found.get("add", ())), tuple(found.get("remove", ()))
        if not add and not remove:
            raise BadRequestError("The body needs add or remove, with at least one tag.")
        if set(add) & set(remove):
            raise BadRequestError("A tag can't be in both add and remove.")
        return TagThread(**on, add=add, remove=remove)
    found = await body(request, (), ("reason",), ("reason",))
    return CHANGES[kind](**on, reason=found.get("reason"))


def thread_filters(request: web.Request) -> tuple[tuple[ThreadStatus, ...], tuple[str, ...]]:
    """?status= (open or completed, every one when none is given) and ?tag=, repeatable."""
    asked = request.query.getall("status", [])
    if any(each not in ThreadStatus.__members__.values() for each in asked):
        raise BadRequestError("status must be open or completed.")
    statuses = tuple(ThreadStatus(each) for each in asked) or tuple(ThreadStatus)
    return statuses, tuple(request.query.getall("tag", []))
