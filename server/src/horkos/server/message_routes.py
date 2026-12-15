"""The message routes: read a thread's messages a page at a time, post one, and read one by id.
Every one needs the access token or a browser session, as every route not in the access step's
OPEN_ROUTES does.

    GET  /api/rooms/{room}/threads/{thread}/messages   {"messages", "cursor"}, ?limit= and ?before=
    POST /api/rooms/{room}/threads/{thread}/messages   201 {"message"}, Location; 200 on a retry
    GET  /api/messages/{message}                       {"message"}

A page is newest first: `limit` is 1 to 200, 50 by default, and `before` a seq, such as the
cursor of the page before. {message} is a message's id with the current messages.id_prefix in
any case (M-1042, m-1042), or its number alone (1042). A message is permanent: there's no route
to edit or delete one. Its text is Markdown as typed, returned as stored, never rendered here.
A post's body may hold `files`, the ids of files already uploaded to its room
(horkos.threads.attachments): ids, never bytes, so these routes keep the server's body limit.
Every message's JSON shows its files as GET /api/files/{file} does, from the thread service's
file book (horkos.threads.describe).
Reading the ledger and posting both run in a worker thread (asyncio.to_thread). Sources, checked
14 Dec 2026: https://www.rfc-editor.org/rfc/rfc9110.html (201 and Location) and
https://docs.aiohttp.org/en/stable/web_reference.html (json_response, match_info).
"""

import asyncio

from aiohttp import web

from horkos.logs import log_context
from horkos.server import room_bodies
from horkos.server import thread_bodies as bodies
from horkos.server.context import CONTEXT
from horkos.server.room_routes import answered
from horkos.server.thread_lookup import found, service, who
from horkos.threads.describe import message_id, message_json
from horkos.threads.errors import message_not_found
from horkos.threads.events import post_key
from horkos.threads.messages import message_page, message_seq, one_message

MESSAGES = "/api/rooms/{room}/threads/{thread}/messages"
MESSAGE = "/api/messages/{message}"


@answered
async def list_messages(request: web.Request) -> web.Response:
    thread = found(request)
    with log_context(room=thread.room, thread=thread.id):
        limit, before = room_bodies.page_query(request)
        reader = request.app[CONTEXT].ledger.reader
        prefix, files = service(request).settings.messages.id_prefix, service(request).file_book()
        page = await asyncio.to_thread(message_page, reader, thread, limit, before)
        messages = [message_json(each, prefix, files) for each in page.messages]
        return web.json_response({"messages": messages, "cursor": page.cursor})


@answered
async def post_message(request: web.Request) -> web.Response:
    key = room_bodies.idempotency_key(request)
    room, thread = request.match_info["room"], request.match_info["thread"]
    with log_context(room=room, thread=thread):
        action = await bodies.read_post(request, room, thread, who(request), key and post_key(key))
        done = await asyncio.to_thread(service(request).handle, action)
        prefix = service(request).settings.messages.id_prefix
        posted = done.posted
        assert posted is not None  # noqa: S101 - every post's outcome holds its message.
        body = {"message": message_json(posted, prefix, service(request).file_book())}
        if not done.changed:
            return web.json_response(body)
        location = f"/api/messages/{message_id(prefix, posted.seq)}"
        return web.json_response(body, status=201, headers={"Location": location})


@answered
async def get_message(request: web.Request) -> web.Response:
    reference = request.match_info["message"]
    prefix = service(request).settings.messages.id_prefix
    seq = message_seq(reference, prefix)
    reader = request.app[CONTEXT].ledger.reader
    stored = await asyncio.to_thread(one_message, reader, seq) if seq is not None else None
    if stored is None:
        raise message_not_found(reference, prefix)
    room, thread = (str(stored.payload.get(name)) for name in ("room", "thread"))
    with log_context(room=room, thread=thread):
        found = message_json(stored, prefix, service(request).file_book())
        return web.json_response({"message": found})


def add_message_routes(app: web.Application) -> None:
    app.router.add_get(MESSAGES, list_messages)
    app.router.add_post(MESSAGES, post_message)
    app.router.add_get(MESSAGE, get_message)
