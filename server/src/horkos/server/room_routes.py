"""The /api/rooms routes: list, open, read, rename, pause, resume and end rooms, and read one's
history. Every one needs the access token or a browser session, as every route not in the access
step's OPEN_ROUTES does.

    GET   /api/rooms?status=...            {"rooms", "counts", "max_active"}
    POST  /api/rooms                       201 {"room"}, Location and ETag; 200 on a retried key
    GET   /api/rooms/{room}                {"room"}, ETag
    GET   /api/rooms/{room}/history        {"entries", "cursor"}, ?limit= and ?before=
    PATCH /api/rooms/{room}                {"room", "changed"}, a new title
    POST  /api/rooms/{room}/pause|resume|end   {"room", "changed"}, an optional reason

{room} is an id in any case or a number. `by` is the operator's handle: only the operator holds
the token or a session (ADR-0009). `via` is the credential's label, token or session:<8 hex>. A
change goes through the one RoomService in a thread, since it commits to SQLite and may wait on
the disk; reading the book needs no thread. Every response with one room has its ETag, the
room's revision as a strong tag, and each change takes If-Match (horkos.server.room_bodies).
Statuses (RFC 9110): 201 with Location for a new room; 400 for a body that can't be read; 404,
409, 412 and 422 for a refusal, as a problem detail with its code, its fix and, for 412, the
room's current revision. PATCH is RFC 5789's. Sources, checked 14 Dec 2026:
https://www.rfc-editor.org/rfc/rfc9110.html, https://www.rfc-editor.org/rfc/rfc5789.html and
https://docs.aiohttp.org/en/stable/web_reference.html (add_patch, json_response, match_info).
"""

import asyncio
from collections.abc import Awaitable, Callable

from aiohttp import web

from horkos.files import FileRefused
from horkos.logs import log_context
from horkos.rooms import Create, RoomError, RoomService
from horkos.rooms.describe import etag, ordered, room_json
from horkos.rooms.errors import not_found
from horkos.rooms.events import create_key
from horkos.rooms.history import room_history
from horkos.rooms.model import Room
from horkos.server import room_bodies as bodies
from horkos.server.context import CONTEXT, REQUEST
from horkos.server.problems import problem

ROOMS, ROOM = "/api/rooms", "/api/rooms/{room}"
type Route = Callable[[web.Request], Awaitable[web.StreamResponse]]


def answered(route: Route) -> Route:
    """`route`, with a request it can't read answered 400, and a room's, thread's or file's refusal
    as its problem detail: its code, its fix and its facts, such as the current revision for 412."""

    async def answer(request: web.Request) -> web.StreamResponse:
        try:
            return await route(request)
        except bodies.BadRequestError as bad:
            return problem(request, 400, bad.detail)
        except RoomError as error:
            return problem(request, error.status, error.what, code=error.code,
                           extra={"fix": error.fix, **error.extra})  # fmt: skip
        except FileRefused as error:
            return problem(request, error.status, error.what, code=error.code,
                           extra={"fix": error.fix})  # fmt: skip

    return answer


def _service(request: web.Request) -> RoomService:
    return request.app[CONTEXT].rooms


def _who(request: web.Request) -> dict[str, str]:
    return {"by": request.app[CONTEXT].config.config.operator.handle, "via": request[REQUEST].auth}


def _one(room: Room, status: int = 200, **extra: object) -> web.Response:
    return web.json_response({"room": room_json(room), **extra}, status=status,
                             headers={"ETag": etag(room)})  # fmt: skip


def _found(request: web.Request) -> Room:
    """The room the path names, or RoomError rooms.not-found."""
    reference = request.match_info["room"]
    room = _service(request).book.find(reference)
    if room is None:
        raise not_found(reference)
    return room


@answered
async def list_rooms(request: web.Request) -> web.Response:
    wanted = bodies.statuses(request)
    service = _service(request)
    rooms = [room_json(room) for room in ordered(service.book, wanted)]
    return web.json_response({"rooms": rooms, "counts": service.book.counts(),
                              "max_active": service.settings.max_active})  # fmt: skip


@answered
async def create_room(request: web.Request) -> web.Response:
    key = bodies.idempotency_key(request)
    body = await bodies.read_body(request, bodies.CreateBody)
    action = Create(**_who(request), title=body.title, paused=body.paused,
                    key=create_key(key) if key is not None else None)  # fmt: skip
    done = await asyncio.to_thread(_service(request).handle, action)
    with log_context(room=done.room.id):
        if not done.changed:
            return _one(done.room)
        response = _one(done.room, 201)
        response.headers["Location"] = f"{ROOMS}/{done.room.id}"
        return response


@answered
async def get_room(request: web.Request) -> web.Response:
    room = _found(request)
    with log_context(room=room.id):
        return _one(room)


@answered
async def history(request: web.Request) -> web.Response:
    room = _found(request)
    with log_context(room=room.id):
        limit, before = bodies.page_query(request)
        reader = request.app[CONTEXT].ledger.reader
        page = await asyncio.to_thread(room_history, reader, room, limit, before)
        return web.json_response({"entries": list(page.entries), "cursor": page.cursor})


def _changer(kind: str) -> Route:
    """The route of one change to a room: rename, pause, resume or end. The body is read before
    the room is looked up, so a bad body is refused first, by the order of checks."""

    async def change(request: web.Request) -> web.Response:
        reference = request.match_info["room"]
        room = _service(request).book.find(reference)
        with log_context(room=room.id if room else reference):
            action = await bodies.read_change(request, kind, reference, _who(request))
            done = await asyncio.to_thread(_service(request).handle, action)
            return _one(done.room, changed=done.changed)

    return answered(change)


def add_room_routes(app: web.Application) -> None:
    app.router.add_get(ROOMS, list_rooms)
    app.router.add_post(ROOMS, create_room)
    app.router.add_get(ROOM, get_room)
    app.router.add_patch(ROOM, _changer("rename"))
    app.router.add_get(ROOM + "/history", history)
    for kind in bodies.CHANGES:
        app.router.add_post(f"{ROOM}/{kind}", _changer(kind))
