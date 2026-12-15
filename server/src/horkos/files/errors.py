"""FileRefused: why a file wasn't kept, as what happened and the fix, with its code in the error
catalogue (horkos.errors.file_codes) and the HTTP status the upload route answers with (P1.3-6c).

Each function below makes one refusal, so every message is written once. None holds a file's
bytes, and none is ever logged: a message can hold the file's name, which is what a person typed.

A room past its quota is 413 Content Too Large: RFC 9110 15.5.14 says it means "the server is
refusing to process a request because the request content is larger than the server is willing
or able to process", and what it's willing to take is what the room has left. It isn't temporary
in the sense of a time to retry after, so it's sent with no Retry-After. An ended room and a
reused Idempotency-Key are 409 Conflict (15.5.10): "a conflict with the current state of the
target resource" that "the user might be able to resolve". The Idempotency-Key draft (revision
-09, 21 Nov 2026) suggests 422 for a reused key; Horkos answers 409, as rooms and threads do.
Sources, checked 14 Dec 2026: https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.14,
https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.10 and
https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/.

The routes add four (P1.3-6c): an upload with no Content-Length is 411 Length Required, "the
server refuses to accept the request without a defined Content-Length" (15.5.12); one that ends
short of its length is 400; and a file reference that names no record, or a record whose bytes
are gone, is 404. Source, checked 15 Dec 2026: https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.12.
"""

from collections.abc import Iterable

MIB = 1024 * 1024
ENDED_FIX = "an ended room stays for the record: read it, or open a new room with horkos rooms new."
FORMATS = {"image": "PNG, JPEG, GIF or WebP images", "pdf": "PDFs", "text": "UTF-8 text"}
"""How each kind in files.kinds is named in a fix."""


class FileRefused(Exception):  # noqa: N818 (named for what happened)
    """A file wasn't kept: `what` happened and the `fix`, its catalogue `code`, and the HTTP
    `status` P1.3-6c answers with. Nothing of the file is left behind when it's raised."""

    def __init__(self, what: str, fix: str, code: str, status: int) -> None:
        super().__init__(what)
        self.what, self.fix, self.code, self.status = what, fix, code, status


def kept(kinds: Iterable[str]) -> str:
    """The formats `kinds` keeps, in words: "PNG, JPEG, GIF or WebP images, PDFs and UTF-8 text"."""
    words = [FORMATS[kind] for kind in kinds]
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def mib(size: int) -> str:
    """`size` in MiB and bytes, as people read it: "25 MiB (26214400 bytes)"."""
    shown = f"{size / MIB:.{2 if size >= MIB else 4}f}".rstrip("0").rstrip(".")
    return f"{shown} MiB ({size} bytes)"


def too_large(limit: int) -> FileRefused:
    return FileRefused(
        f"The file is larger than files.max_bytes, {mib(limit)}.",
        "send a smaller file, or raise files.max_bytes in horkos.yaml, then restart the server.",
        "files.too-large", 413,
    )  # fmt: skip


def empty() -> FileRefused:
    return FileRefused("The file is empty: it has no bytes.",
                       "send the file again, and check that it holds something.",
                       "files.empty", 422)  # fmt: skip


def format_refused(seen: str, kinds: Iterable[str], first: str = "") -> FileRefused:
    """`seen` says what the file looks like; `first` is a fix that comes before the usual one."""
    return FileRefused(f"The file {seen}.", f"{first}send {kept(kinds)}, the formats files.kinds "
                       "keeps.", "files.format-refused", 415)  # fmt: skip


def kind_left_out(shown: str, kind: str, kinds: Iterable[str]) -> FileRefused:
    return FileRefused(
        f"The file is {shown}, and files.kinds leaves {kind} out.",
        f"send {kept(kinds)}, or add {kind} to files.kinds in horkos.yaml, then restart the "
        "server.",
        "files.format-refused", 415,
    )  # fmt: skip


def name_mismatch(what: str, fix: str) -> FileRefused:
    return FileRefused(what, fix, "files.name-mismatch", 422)


def bad_name(what: str, fix: str) -> FileRefused:
    return FileRefused(what, fix, "files.bad-name", 422)


def disk_full() -> FileRefused:
    return FileRefused("The disk holding the state folder is full, so the file wasn't kept.",
                       "free some space on that disk, then send the file again.",
                       "files.disk-full", 507)  # fmt: skip


def room_ended(room: str) -> FileRefused:
    return FileRefused(f"{room} has ended, so it takes no new file.", ENDED_FIX,
                       "files.room-ended", 409)  # fmt: skip


def room_full(room: str, usage: int, quota: int, size: int) -> FileRefused:
    return FileRefused(
        f"{room} holds {mib(usage)} of files.room_quota_bytes, {mib(quota)}, so this file, "
        f"{mib(size)}, doesn't fit.",
        "upload it to another room, or raise files.room_quota_bytes in horkos.yaml, then restart "
        "the server.",
        "files.room-full", 413,
    )  # fmt: skip


def key_reused(record: str) -> FileRefused:
    return FileRefused(f"This Idempotency-Key recorded {record}, with a different room, file or "
                       "name.", "send a new key for a new upload, and reuse a key only to retry "
                       "the same upload.", "files.key-reused", 409)  # fmt: skip


def no_name() -> FileRefused:
    return bad_name("The upload has no name.", "send it as ?name=, such as ?name=notes.txt.")


def length_required() -> FileRefused:
    return FileRefused("The upload has no Content-Length, so its size can't be checked first.",
                       "send the file's length in Content-Length, not as a chunked body.",
                       "files.length-required", 411)  # fmt: skip


def incomplete(got: int, length: int) -> FileRefused:
    return FileRefused(f"The upload ended after {got} of {length} bytes.",
                       "send the whole file again.", "files.incomplete", 400)  # fmt: skip


def not_found(reference: str, prefix: str) -> FileRefused:
    shown = reference if len(reference) <= 64 and reference.isprintable() else "with that name"
    return FileRefused(f"There's no file {shown}.", f"use a file's id, such as {prefix}-1042, or "
                       "its number: GET /api/rooms/{room}/files lists a room's files.",
                       "files.not-found", 404)  # fmt: skip


def content_missing(file: str) -> FileRefused:
    return FileRefused(f"{file} is recorded, but its bytes aren't in the state folder.",
                       "restore the state folder from a backup; horkos files check lists every "
                       "missing file.", "files.content-missing", 404)  # fmt: skip
