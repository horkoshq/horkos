"""The files' events, of the store (P1.3-6a) and of records (P1.3-6b), registered by events.py
in the files area: here so the registry stays a module of its own size. Each row is the name,
the level and the description, as events.register takes them.

A file's name is what a person typed, so no record holds one, and none holds a file's bytes: a
file is named by the first 12 digits of its SHA-256.
"""

from typing import Literal

type FileLevel = Literal["info", "warning", "error"]

# fmt: off
FILE_EVENTS: tuple[tuple[str, FileLevel, str], ...] = (
    ("files.stored", "info", "A file was kept: the first 12 digits of its SHA-256, its size in "
     "bytes, its kind, and existed, true when the same bytes were kept already. Never its name."),
    ("files.refused", "info", "A file wasn't kept: the code, such as files.too-large, and its "
     "size so far in bytes. Nothing of it is left behind. Never its name."),
    ("files.incoming_cleared", "info", "The store removed uploads that never finished, left in "
     "files/incoming/ by a stop or a crash, as it opened: how many."),
    ("files.stray", "warning", "Something in files/sha256/ isn't a stored file, so it's ignored: "
     "how many. It wasn't put there by Horkos; move it out while no server runs."),
    ("files.loaded", "info", "The server read its file records from the ledger at start: how "
     "many files, in how many rooms, and the bytes they name, each distinct file once."),
    ("files.recorded", "info", "A file was recorded for a room: its id, the room, its size, its "
     "kind, existed, true when its bytes were stored already, by and via. Never its name."),
    ("files.swept", "info", "At start, stored files no record names were removed: how many, and "
     "their bytes. They're left by uploads refused after their bytes were kept."),
    ("files.missing", "warning", "At start, files the ledger records aren't in files/sha256/: "
     "how many. The server starts; restore the state folder from a backup to get them back."),
    ("files.listener_failed", "error", "Code told of a recorded file raised: the error, the room "
     "and the file's id. The record stands, and the next listener is still told."),
    ("files.upload_refused", "info", "An upload was refused: the code, the status, the bytes "
     "read so far, and the room. Nothing of it was recorded. Never its name."),
    ("files.content_missing", "error", "A download found its file recorded but its bytes gone "
     "from files/sha256/: the file's id and an error id. Restore the state folder from a backup."),
)
# fmt: on
