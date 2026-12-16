"""A file as the routes and commands show it: its JSON, its size in words, the record a file
reference names, and the headers its download is sent with (horkos.server.file_routes).

A file reference is the id with the current files.id_prefix in any case (F-1042, f-1042), or the
number alone (1042). Anything else, or a seq that isn't a file record, is files.not-found.

The download headers make every download a download, never a page:
- Content-Type is the record's media_type, told from the bytes (horkos.files.formats): text/plain;
  charset=utf-8 for all text, HTML and SVG included.
- Content-Disposition is attachment (RFC 6266, 4.2: the recipient "should prompt the user to save
  the response locally"), with both names. filename*=UTF-8''<name> carries the real name, each
  byte outside RFC 8187's attr-char percent-encoded; filename="<fallback>" comes first, for
  clients that read only it, as RFC 6266's appendix D advises. The fallback is the name in NFKD
  with its combining marks dropped, so é becomes e, then each character that is still not ASCII,
  and each ", \\ and ;, replaced with _. A recipient that has both "SHOULD pick filename*".
- Content-Digest is sha-256=:<base64 of the digest>: (RFC 9530, 2), a Structured Fields byte
  sequence of the record's sha256, so any client can check the bytes it got.
- Accept-Ranges: none, since there are no partial downloads.
Sources, checked 15 Dec 2026: https://www.rfc-editor.org/rfc/rfc6266.html,
https://www.rfc-editor.org/rfc/rfc8187.html#section-3.2.1 and
https://www.rfc-editor.org/rfc/rfc9530.html#section-2
"""

import base64
import re
import unicodedata
from urllib.parse import quote

from horkos.files.errors import not_found
from horkos.files.model import FileBook, FileRecord
from horkos.json_data import JsonData
from horkos.ledger import iso_time

NUMBER = re.compile(r"[1-9][0-9]{0,18}")
ATTR_CHAR = "!#$&+-.^_`|~"
"""RFC 8187's attr-char beyond letters and digits, which quote() never escapes."""
UNITS = ("B", "KiB", "MiB", "GiB", "TiB")
UNSAFE = re.compile(r'[^\x20-\x7e]|["\\;]')
"""What the ASCII fallback name replaces with _."""


def file_json(record: FileRecord) -> dict[str, JsonData]:
    return {"id": record.id, "seq": record.seq, "room": record.room, "name": record.name,
            "size": record.size, "kind": record.kind, "media_type": record.media_type,
            "sha256": record.sha256, "by": record.by, "via": record.via,
            "at": iso_time(record.at), "content": f"/api/files/{record.id}/content"}  # fmt: skip


def size_words(size: int) -> str:
    """`size` in plain units, to one decimal place: 512 B, 48.2 KiB, 1 GiB."""
    value, unit = float(size), "B"
    for unit in UNITS:
        if value < 1024 or unit == UNITS[-1]:
            break
        value /= 1024
    return f"{size} B" if unit == "B" else f"{value:.1f}".removesuffix(".0") + f" {unit}"


def file_seq(reference: str, prefix: str) -> int | None:
    """The seq a file reference names, or None when it isn't one."""
    head, dash, number = reference.rpartition("-")
    if dash and head.upper() != prefix:
        return None
    return int(number) if number.isascii() and NUMBER.fullmatch(number) else None


def find_file(book: FileBook, reference: str) -> FileRecord:
    """The record `reference` names, or FileRefused files.not-found."""
    seq = file_seq(reference, book.prefix)
    if seq is None or (record := book.record(seq)) is None:
        raise not_found(reference, book.prefix)
    return record


def fallback_name(name: str) -> str:
    """`name` in printable ASCII, for clients that don't read filename*."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return UNSAFE.sub("_", plain)


def download_headers(record: FileRecord) -> dict[str, str]:
    """The headers a download of `record` is sent with, as above."""
    encoded = quote(record.name, safe=ATTR_CHAR)
    digest = base64.b64encode(bytes.fromhex(record.sha256)).decode("ascii")
    return {
        "Content-Type": record.media_type,
        "Content-Length": str(record.size),
        "Content-Disposition": f'attachment; filename="{fallback_name(record.name)}"; '
        f"filename*=UTF-8''{encoded}",
        "Content-Digest": f"sha-256=:{digest}:",
        "Accept-Ranges": "none",
    }
