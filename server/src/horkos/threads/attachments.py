"""Attachments: a message carries files its room already holds, named by id, never their bytes.

A file is uploaded to a room first, then a message attaches it by id, so a message never carries
bytes, only the ids of files its room already holds:

    POST /api/rooms/R-2/files?name=checkout%20bug.png   (the bytes)
         -> 201 {"file": {"id": "F-1042", ...}}
    POST /api/rooms/R-2/threads/checkout-api/messages
         {"text": "The retry path fails here.", "files": ["F-1042"]}
         -> 201 {"message": {..., "files": [{F-1042's JSON}]}}

- Two steps, never one. A post carries ids, so the message routes keep the server's body limit,
  and an upload that fails never leaves half a message.
- Same room only. A room is the unit of access, quota and backups, and later of deletion
  (P5.9-4): a message pointing into another room would break when that room's content is
  deleted, and would let one room read another's files.
- Permanent and exact. A message and a file record are both permanent, so the seqs a message
  stores (horkos.threads.events) always name the same bytes, name and size. Nothing is copied.
- Text is still required: every message says something, and an agent reads the text first.

A file reference is the id with the current files.id_prefix in any case (F-1042, f-1042), or the
number alone (1042), as the file routes take it (horkos.files.describe.file_seq). A post's two
attachment steps, in its order of checks (horkos.threads.decide):

2. check_list, the list by itself, needing no book but the file prefix: more than
   messages.max_files references is 422 messages.too-many-files; then each reference in the order
   sent: one that isn't a file reference is 422 messages.unknown-file, and one naming a file named
   before (F-12 and 12) is 422 messages.duplicate-file.
8. check_files, after the room, thread, retry and status checks: each file in the order sent has a
   record, or 422 messages.unknown-file, and the record is of the post's room, or 422
   messages.file-elsewhere, with the file and its room as extra members.

422, not 404: the URL names a thread, and it exists; what's wrong is inside the body, which
RFC 9110 answers with 422: the server understands the content "and the syntax of the request
content is correct, but it was unable to process the contained instructions" (15.5.21). Extra
members are RFC 9457's, section 3.2: a problem type "MAY extend the problem details object with
additional members", and clients ignore those they don't know. Sources, checked 15 Dec 2026:
https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.21 and
https://www.rfc-editor.org/rfc/rfc9457.html#section-3.2

Both steps decide under the room service's lock (ADR-0011), as every post does, and a file record
is never removed, so a file that was there when the post was decided is there when it's read.

The four refusals are here, not in horkos.threads.errors, which they would take past 150 lines.
They name files and rooms by id: a reference that isn't a file reference might be a file's name,
so it's never shown. Their codes are in horkos.errors.thread_codes.
"""

from horkos.files.describe import file_seq
from horkos.files.model import FileBook
from horkos.rooms import Room
from horkos.threads.errors import ThreadError

UNKNOWN = "messages.unknown-file"


def too_many_files(count: int, max_files: int) -> ThreadError:
    if max_files == 0:
        return ThreadError("This server takes no attachments: messages.max_files is 0.",
                           "raise messages.max_files in horkos.yaml, then restart the server.",
                           "messages.too-many-files", 422)  # fmt: skip
    return ThreadError(f"A message takes at most {max_files} files, and this one has {count}.",
                       "post the rest in another message, or raise messages.max_files in "
                       "horkos.yaml.", "messages.too-many-files", 422)  # fmt: skip


def unknown_file(file: str | None, room: str) -> ThreadError:
    """`file` is the id a reference names, or None for one that isn't a file reference. `room` is
    the room as given, or its id once it's found."""
    shown = room if len(room) <= 64 and room.isprintable() else "{room}"
    return ThreadError(f"There's no file {file or 'by that reference'} to attach.",
                       f"upload it to the room first (POST /api/rooms/{shown}/files), then "
                       "attach the id it returns.", UNKNOWN, 422)  # fmt: skip


def duplicate_file(file: str) -> ThreadError:
    return ThreadError(f"{file} is attached twice.", "attach each file once.",
                       "messages.duplicate-file", 422)  # fmt: skip


def file_elsewhere(file: str, owner: str, room: str) -> ThreadError:
    return ThreadError(f"{file} belongs to {owner}, not {room}.", f"upload it to {room}, then "
                       "attach the new id: a message attaches only its own room's files.",
                       "messages.file-elsewhere", 422, {"file": file, "room": owner})  # fmt: skip


def check_list(references: tuple[str, ...], prefix: str, max_files: int,
               room: str) -> tuple[int, ...]:  # fmt: skip
    """Step 2: the seqs `references` name, in the order sent. `room` is the room as given."""
    if len(references) > max_files:
        raise too_many_files(len(references), max_files)
    seqs: list[int] = []
    for reference in references:
        if (seq := file_seq(reference, prefix)) is None:
            raise unknown_file(None, room)
        if seq in seqs:
            raise duplicate_file(f"{prefix}-{seq}")
        seqs.append(seq)
    return tuple(seqs)


def check_files(files: FileBook, room: Room, seqs: tuple[int, ...]) -> None:
    """Step 8: each of `seqs`, in order, is a file record of `room`."""
    for seq in seqs:
        if (record := files.record(seq)) is None:
            raise unknown_file(f"{files.prefix}-{seq}", room.id)
        if record.room != room.id:
            raise file_elsewhere(record.id, record.room, room.id)
