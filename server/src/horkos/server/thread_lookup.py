"""What the thread and message routes share: the service, who asks, the thread a path names, and
one thread as a response. The paths are in horkos.server.thread_routes."""

import asyncio

from aiohttp import web

from horkos.rooms.errors import not_found as room_not_found
from horkos.server.context import CONTEXT, REQUEST
from horkos.threads import Thread, ThreadService
from horkos.threads.decision import find_thread
from horkos.threads.describe import etag, thread_json
from horkos.threads.messages import newest_message


def service(request: web.Request) -> ThreadService:
    return request.app[CONTEXT].threads


def who(request: web.Request) -> dict[str, str]:
    return {"by": request.app[CONTEXT].config.config.operator.handle, "via": request[REQUEST].auth}


def found(request: web.Request) -> Thread:
    """The thread the path names, or rooms.not-found or threads.not-found."""
    threads, reference = service(request), request.match_info["room"]
    if (room := threads.rooms.book.find(reference)) is None:
        raise room_not_found(reference)
    rooms, thread = threads.rooms.book, request.match_info["thread"]
    return find_thread(rooms, threads.book, room, thread, threads.settings)


async def one(
    request: web.Request, thread: Thread, status: int = 200, **extra: object
) -> web.Response:
    """`thread` as JSON with its newest message, read in a worker thread, and its ETag."""
    reader = request.app[CONTEXT].ledger.reader
    prefix = service(request).settings.messages.id_prefix
    last = await asyncio.to_thread(newest_message, reader, thread)
    return web.json_response({"thread": thread_json(thread, last, prefix), **extra}, status=status,
                             headers={"ETag": etag(thread)})  # fmt: skip
