"""The /api/rooms/{room}/threads routes: list, open, read, rename, tag, complete and reopen a
room's threads, and read one's lifecycle history. Every one needs the access token or a browser
session, as every route not in the access step's OPEN_ROUTES does.

    GET   /api/rooms/{room}/threads?status=&tag=   {"threads", "counts", "max_open"}
    POST  /api/rooms/{room}/threads                201 {"thread"}, Location and ETag; 200 on a retry
    GET   /api/rooms/{room}/threads/{thread}       {"thread"}, ETag
    GET   .../threads/{thread}/history             {"entries", "cursor"}, ?limit= and ?before=
    PATCH .../threads/{thread}                     {"thread", "changed"}, a new title
    POST  .../threads/{thread}/tags                {"thread", "changed"}, add and remove
    POST  .../threads/{thread}/complete|reopen     {"thread", "changed"}, an optional reason

{room} is a room reference, as for rooms; {thread} a thread id in any case. `by` is the
operator's handle (ADR-0009), `via` the credential's label. A change goes through the one
ThreadService in a worker thread, as does every read of the disk: a thread's newest message
(last_message) and its history. The body is read before the room is looked up, so a bad body is
refused first, by the order of checks. Statuses (RFC 9110): 201 with Location; 400 for a request
that can't be read; 404, 409, 412 and 422 for a refusal, a problem detail with its code and fix.
Sources, checked 14 Dec 2026: https://www.rfc-editor.org/rfc/rfc9110.html and
https://docs.aiohttp.org/en/stable/web_reference.html (two path parameters in match_info,
json_response, add_patch); asyncio.to_thread, https://docs.python.org/3/library/asyncio-task.html
"""

import asyncio
from urllib.parse import quote

from aiohttp import web

from horkos.ledger import LedgerReader
from horkos.logs import log_context
from horkos.rooms.errors import not_found as room_not_found
from horkos.server import room_bodies
from horkos.server import thread_bodies as bodies
from horkos.server.context import CONTEXT
from horkos.server.room_routes import Route, answered
from horkos.server.thread_lookup import found, one, service, who
from horkos.threads import Thread
from horkos.threads.decision import main_title
from horkos.threads.describe import ordered, thread_json
from horkos.threads.events import open_key
from horkos.threads.history import thread_history
from horkos.threads.messages import newest_message
from horkos.threads.model import main_of

THREADS = "/api/rooms/{room}/threads"
THREAD = THREADS + "/{thread}"


def _listed(reader: LedgerReader, threads: list[Thread], prefix: str) -> list[object]:
    return [thread_json(t, last, prefix) for t, last in ordered((t, newest_message(reader, t))
                                                                 for t in threads)]  # fmt: skip


@answered
async def list_threads(request: web.Request) -> web.Response:
    statuses, tags = bodies.thread_filters(request)
    threads, reference = service(request), request.match_info["room"]
    if (room := threads.rooms.book.find(reference)) is None:
        raise room_not_found(reference)
    with log_context(room=room.id):
        every = [main_of(room, main_title(threads.settings)), *threads.book.in_room(room.id)]
        counts = {str(each): sum(str(t.status) == str(each) for t in every)
                  for each in ("open", "completed")}  # fmt: skip
        chosen = [t for t in every if t.status in statuses and set(tags) <= set(t.tags)]
        reader, prefix = request.app[CONTEXT].ledger.reader, threads.settings.messages.id_prefix
        listed = await asyncio.to_thread(_listed, reader, chosen, prefix)
        return web.json_response({"threads": listed, "counts": counts,
                                  "max_open": threads.settings.threads.max_open})  # fmt: skip


@answered
async def open_thread(request: web.Request) -> web.Response:
    key = room_bodies.idempotency_key(request)
    reference = request.match_info["room"]
    action = await bodies.read_open(request, reference, who(request), key and open_key(key))
    room = service(request).rooms.book.find(reference)
    with log_context(room=room.id if room else reference):
        done = await asyncio.to_thread(service(request).handle, action)
    with log_context(room=done.thread.room, thread=done.thread.id):
        if not done.changed:
            return await one(request, done.thread)
        response = await one(request, done.thread, 201)
        path = f"/api/rooms/{done.thread.room}/threads/{quote(done.thread.id, safe='')}"
        response.headers["Location"] = path
        return response


@answered
async def get_thread(request: web.Request) -> web.Response:
    thread = found(request)
    with log_context(room=thread.room, thread=thread.id):
        return await one(request, thread)


@answered
async def history(request: web.Request) -> web.Response:
    thread = found(request)
    with log_context(room=thread.room, thread=thread.id):
        limit, before = room_bodies.page_query(request)
        reader = request.app[CONTEXT].ledger.reader
        page = await asyncio.to_thread(thread_history, reader, thread, limit, before)
        return web.json_response({"entries": list(page.entries), "cursor": page.cursor})


def _changer(kind: str) -> Route:
    """The route of one change to a thread: rename, tags, complete or reopen."""

    async def change(request: web.Request) -> web.Response:
        room, thread = request.match_info["room"], request.match_info["thread"]
        with log_context(room=room, thread=thread):
            on = {**who(request), "room": room, "thread": thread,
                  "if_match": room_bodies.if_match(request)}  # fmt: skip
            action = await bodies.read_change(request, kind, on)
            done = await asyncio.to_thread(service(request).handle, action)
            return await one(request, done.thread, changed=done.changed)

    return answered(change)


def add_thread_routes(app: web.Application) -> None:
    app.router.add_get(THREADS, list_threads)
    app.router.add_post(THREADS, open_thread)
    app.router.add_get(THREAD, get_thread)
    app.router.add_patch(THREAD, _changer("rename"))
    app.router.add_get(THREAD + "/history", history)
    for kind in ("tags", "complete", "reopen"):
        app.router.add_post(f"{THREAD}/{kind}", _changer(kind))
