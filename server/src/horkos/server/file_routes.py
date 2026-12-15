"""The file routes: list a room's files, read one record, download its bytes, and add_file_routes,
which adds them with the upload (horkos.server.file_upload). Every one needs the access token or
a browser session, as every route not in the access step's OPEN_ROUTES does.

    POST /api/rooms/{room}/files?name=   201 {"file"}, Location; 200 unchanged (file_upload)
    GET  /api/rooms/{room}/files         {"files", "cursor", "usage": {"bytes", "quota"}}
    GET  /api/files/{file}               {"file"}
    GET  /api/files/{file}/content       the bytes, as a download; HEAD gives the headers alone

A room's files are newest first, read from the book in memory: `limit` 1 to 200, 50 by default,
and `before` a seq, such as the cursor of the page before. `usage` is the bytes the room holds,
each distinct file once, and `quota` files.room_quota_bytes. An ended room still lists its files:
reading always works. {file} is the id with the current files.id_prefix in any case (F-1042,
f-1042) or the number alone (1042), else 404 files.not-found (horkos.files.describe).

A download is streamed in 256 KiB chunks, each read in a worker thread, with the headers
horkos.files.describe gives: Content-Type, Content-Length, Content-Disposition: attachment with
filename and filename*, Content-Digest and Accept-Ranges: none. It's marked SANDBOXED, so the
security headers step sends "default-src 'none'; sandbox" instead of the page policy, with
nosniff, no-store and the rest. There's no inline mode, and never will be: the API takes a Bearer
token, never a cookie (ADR-0009), so a browser can't load /api/files/... from an <img> tag. The
web app fetches the bytes with its token and shows them from a blob, so every response can be an
attachment, always. A record whose bytes aren't in the store is 404 files.content-missing, logged
once as files.content_missing with an error id and the file's id, never its name. HEAD on a GET
route is aiohttp's add_get default, and it gets the GET's headers (RFC 9110, 9.3.2). Sources,
checked 15 Dec 2026: https://docs.aiohttp.org/en/stable/web_reference.html (StreamResponse
prepare, write and write_eof; add_get's allow_head) and https://www.rfc-editor.org/rfc/rfc9110.html
"""

import asyncio

from aiohttp import web

from horkos.files.describe import download_headers, file_json, find_file
from horkos.files.errors import content_missing
from horkos.logs import log_context, log_error
from horkos.rooms.errors import not_found as room_not_found
from horkos.server import room_bodies
from horkos.server.file_upload import CHUNK, ROOM_FILES, UPLOAD, service, upload_file
from horkos.server.middleware.security_headers import SANDBOXED
from horkos.server.problems import problem
from horkos.server.room_routes import answered

FILE = "/api/files/{file}"


@answered
async def list_files(request: web.Request) -> web.Response:
    files, reference = service(request), request.match_info["room"]
    if (room := files.rooms.book.find(reference)) is None:
        raise room_not_found(reference)
    with log_context(room=room.id):
        limit, before = room_bodies.page_query(request)
        book = files.book
        newer = [each for each in book.in_room(room.id) if before is None or each.seq < before]
        page = newer[:limit]
        cursor = page[-1].seq if len(newer) > limit else None
        usage = {"bytes": book.usage(room.id), "quota": files.settings.room_quota_bytes}
        return web.json_response({"files": [file_json(each) for each in page], "cursor": cursor,
                                  "usage": usage})  # fmt: skip


@answered
async def get_file(request: web.Request) -> web.Response:
    record = find_file(service(request).book, request.match_info["file"])
    with log_context(room=record.room, file=record.id):
        return web.json_response({"file": file_json(record)})


@answered
async def file_content(request: web.Request) -> web.StreamResponse:
    files = service(request)
    record = find_file(files.book, request.match_info["file"])
    with log_context(room=record.room, file=record.id):
        try:
            source = await asyncio.to_thread(files.store.open_file, record.sha256)
        except FileNotFoundError:
            missing = content_missing(record.id)
            error_id = log_error(missing, event="files.content_missing", file=record.id,
                                 affected=f"the download of {record.id}",
                                 action="answered 404 files.content-missing")  # fmt: skip
            return problem(request, 404, missing.what, code=missing.code, error_id=error_id,
                           extra={"fix": missing.fix})  # fmt: skip
        try:
            response = web.StreamResponse(headers=download_headers(record))
            response[SANDBOXED] = True
            await response.prepare(request)
            if request.method != "HEAD":
                while chunk := await asyncio.to_thread(source.read, CHUNK):
                    await response.write(chunk)
            await response.write_eof()
            return response
        finally:
            source.close()


def add_file_routes(app: web.Application) -> None:
    """The file routes. The upload is a resource of its own, named files.upload, so the limits
    step gives it alone its larger limit: aiohttp names a resource, not a method."""
    app.router.add_get(ROOM_FILES, list_files)
    app.router.add_post(ROOM_FILES, upload_file, name=UPLOAD)
    app.router.add_get(FILE, get_file)
    app.router.add_get(FILE + "/content", file_content)
