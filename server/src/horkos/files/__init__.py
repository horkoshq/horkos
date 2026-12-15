"""horkos.files: Horkos keeps each file you attach once, named by the SHA-256 of its bytes, in your
state folder: it checks the size, the format and the name as the bytes arrive, and either keeps
the whole file or keeps nothing.

The layout, in the state folder:

    files/
      sha256/
        9f/
          9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08
      incoming/
        7c1e0b9a4f2d.part     an upload being written; never a stored file

A stored file's name is its SHA-256 as 64 lowercase hex digits, in a folder named by its first
two, so no folder holds more than 256 folders, and every name is one any system can hold: no name
a person typed ever touches the disk. incoming/ is in the same files/ folder, so the move into
sha256/ is os.replace on one file system, which is atomic. files/ isn't in a backup yet: P1.3-6e
adds it.

The package:
- store.py: FileStore: open, upload, path_of, open_file, has, verify and hashes;
- upload.py: Upload, written chunk by chunk, then finished or left, and Stored, what it kept;
- formats.py: the signature table, telling the format, and the UTF-8 text check;
- names.py: clean_file_name, and the rule that an image's or a PDF's name says its format;
- errors.py: FileRefused, with what happened, the fix, its code and its HTTP status.

Nothing here touches the ledger: file records, ids, quotas and the sweep of stored files no
record names are P1.3-6b's; the routes P1.3-6c's.
"""

from horkos.files.errors import FileRefused
from horkos.files.formats import Format, tell
from horkos.files.names import check_name, clean_file_name
from horkos.files.store import FileStore
from horkos.files.upload import Stored, Upload

__all__ = [
    "FileRefused",
    "FileStore",
    "Format",
    "Stored",
    "Upload",
    "check_name",
    "clean_file_name",
    "tell",
]
