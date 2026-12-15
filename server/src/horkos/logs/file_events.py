"""The file store's events (P1.3-6a), registered by events.py in the files area: here so the
registry stays a module of its own size. Each row is the name, the level and the description,
as events.register takes them.

A file's name is what a person typed, so no record holds one, and none holds a file's bytes: a
file is named by the first 12 digits of its SHA-256.
"""

from typing import Literal

type FileLevel = Literal["info", "warning"]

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
)
# fmt: on
