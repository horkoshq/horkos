"""POST /api/rooms/{room}/files?name=<name>: upload one file to a room.

An upload streams a file's bytes straight into the store, checking the size, quota, format and
name before and as they arrive, and a download always hands the file back as a download, never as
a page a browser could run (horkos.server.file_routes).

    curl -H "Authorization: Bearer $TOKEN" --data-binary @shot.png \\
         "http://127.0.0.1:8787/api/rooms/R-2/files?name=checkout%20bug.png"

The body is the file's raw bytes with a Content-Length, one file per request: no form data, so
there's no form to parse and no boundary to scan, and the web app and the CLI both send a file
as the body as it is. The request's Content-Type is ignored: the format comes from the bytes
(horkos.files.formats), never from what the sender claims. The name is a query parameter, so a
URL carries any UTF-8 name, percent-encoded, with no header-encoding rules; the server never
logs a query string, and no log record holds the name, since it's what a person typed.
Idempotency-Key, 1 to 64 visible ASCII characters, makes a retry safe (draft -09, 21 Nov 2026).

Answers: 201 {"file"} with Location: /api/files/F-1042 for a new record; 200 {"file"} when
nothing changed, for a retried key or the same bytes under the same name in the same room (unless
step 4 finds no room for the file's size: without a key, it can't know the bytes yet); or a
problem detail with its code and fix. The order of checks is fixed, so two problems always get
the same answer, and steps 1 to 4 run before any byte of the body is read:
1. The name: none is 422 files.bad-name ("The upload has no name."); otherwise the store's name
   rules (horkos.files.names), 422 files.bad-name.
2. The Idempotency-Key's shape, when sent: 400 request.bad.
3. The length: no Content-Length, a chunked body, is 411 files.length-required; one over
   files.max_bytes is 413 files.too-large. The limits step lets this route's body past its
   1 MiB limit and leaves this check to it (horkos.server.middleware.limits).
4. The pre-check, FileService.check_fits: 404 rooms.not-found, 409 files.room-ended or 413
   files.room-full. A pre-check only: step 7 decides. An Idempotency-Key that made a record of
   this room and this Content-Length skips the room's status and quota, so a retry reaches step
   7's retry check and gets its record back, even after the room ended.
5. Stream into the store: store.upload(name), then each 256 KiB chunk of request.content written
   in a worker thread, then finish() in one. A refusal from the store is its own status and code:
   415 files.format-refused, 422 files.name-mismatch, 422 files.empty or 507 files.disk-full.
6. A short body: fewer bytes than Content-Length is 400 files.incomplete ("The upload ended
   after N of M bytes."), and nothing is kept. aiohttp ends a body cut short as a lost
   connection: a ConnectionResetError from the stream by default, or the handler cancelled with
   handler_cancellation. Either way the Upload's with-block removes its .part file.
7. Record: FileService.handle(Record(...)) in a worker thread, the only way a record is made. It
   can still refuse what a racing upload or a room ending caused after step 4; the bytes kept
   then belong to no record, and are swept at the next start (horkos.files.start).

Each refusal is logged as files.upload_refused: its code, status, the bytes read and the room,
when it's one the book holds: the {room} as sent is input, and never logged.

Only this route reads request.content, never read(), text(), json() or post(), so aiohttp's
client_max_size, which only those check, never applies. aiohttp answers Expect: 100-continue at
once, before any middleware, so a client may start sending before step 3 or 4 refuses: that's
harmless, since the refusal ends the exchange before a byte is read. It doesn't resume uploads,
limit a slow one's time (the server listens on loopback for its one operator), or scan files
for viruses. Sources, checked 15 Dec 2026: https://docs.aiohttp.org/en/stable/streams.html
(iter_chunked), https://docs.aiohttp.org/en/stable/web_reference.html (content_length, content),
https://docs.aiohttp.org/en/stable/web_advanced.html (handler cancellation, the Expect header)
and https://www.rfc-editor.org/rfc/rfc9110.html (15.3.2 201 and Location, 15.5.12, 15.5.14).
"""

import asyncio

from aiohttp import web

from horkos.files import FileRefused, FileService, Record, Upload, clean_file_name, upload_key
from horkos.files.describe import file_json
from horkos.files.errors import incomplete, length_required, no_name, too_large
from horkos.logs import event, log_context
from horkos.rooms import RoomError
from horkos.server import room_bodies
from horkos.server.context import CONTEXT
from horkos.server.room_routes import answered
from horkos.server.thread_lookup import who

ROOM_FILES = "/api/rooms/{room}/files"
UPLOAD = "files.upload"
"""The upload route's name: the limits step gives the route of this name files.max_bytes."""
CHUNK = 256 * 1024


def service(request: web.Request) -> FileService:
    return request.app[CONTEXT].files


def _length(request: web.Request, largest: int) -> int:
    length = request.content_length
    if length is None:
        raise length_required()
    if length > largest:
        raise too_large(largest)
    return length


async def _stream(request: web.Request, upload: Upload, length: int) -> None:
    try:
        async for chunk in request.content.iter_chunked(CHUNK):
            await asyncio.to_thread(upload.write, chunk)
    except ConnectionResetError:
        pass  # The client went away: what was read is short of the length, refused below.
    if upload.size < length:
        raise incomplete(upload.size, length)


@answered
async def upload_file(request: web.Request) -> web.Response:
    files, reference = service(request), request.match_info["room"]
    room = files.rooms.book.find(reference)
    room_id, upload = room.id if room else None, None  # Never the reference as sent: it's input.
    with log_context(room=room_id):
        try:
            settings = files.store.settings
            if (sent := request.query.get("name")) is None:
                raise no_name()
            name = clean_file_name(sent, settings.name_max_chars)
            key = room_bodies.idempotency_key(request)
            length = _length(request, settings.max_bytes)
            ledger_key = key and upload_key(key)
            files.check_fits(reference, length, ledger_key)
            with files.store.upload(name) as upload:
                await _stream(request, upload, length)
                stored = await asyncio.to_thread(upload.finish)
            action = Record(room=reference, stored=stored, key=ledger_key, **who(request))
            done = await asyncio.to_thread(files.handle, action)
        except (FileRefused, RoomError, room_bodies.BadRequestError) as error:
            bad = isinstance(error, room_bodies.BadRequestError)
            code, status = error.code, 400 if bad else error.status
            read = upload.size if upload else 0
            event("files.upload_refused", f"Refused an upload ({code}, {status}) after {read} "
                  "bytes.", code=code, status=status, read=read, room=room_id)  # fmt: skip
            raise
    body = {"file": file_json(done.record)}
    with log_context(room=done.record.room, file=done.record.id):
        if not done.changed:
            return web.json_response(body)
        location = f"/api/files/{done.record.id}"
        return web.json_response(body, status=201, headers={"Location": location})
