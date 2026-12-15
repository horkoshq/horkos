"""Upload: one file being written into the store, checked as its bytes arrive.

write(chunk), for each chunk as it comes:
1. count the bytes, and refuse at once past files.max_bytes (files.too-large): nothing past the
   limit is written, so a file too large costs neither disk nor time;
2. feed the SHA-256 (hashlib: "Repeated calls are equivalent to a single call with the
   concatenation of all the arguments", https://docs.python.org/3.12/library/hashlib.html);
3. keep the first HEAD bytes, for the signature;
4. feed the text check, which only records whether the file is still text;
5. write the chunk to the .part file.

finish(): refuse an empty file (files.empty); close the text check with final=True, so a sequence
cut at the end isn't text; tell the format and refuse it unless files.kinds keeps its kind
(files.format-refused); check the name against it (files.name-mismatch); sync and close the file;
then keep it. If sha256/xx/<hash> is there already, the .part file is removed and the stored one
kept: the same bytes are never stored twice. Otherwise sha256/xx/ is made if needed and the .part
file moved there with os.replace, which syncs both folders. Two uploads of the same bytes at once
both finish: the second finds the file, or replaces it with the same bytes, which is harmless.

Whole or nothing: leaving the with-block without finish(), or on any exception, closes and removes
the .part file, so a stored file appears only through os.replace of a synced file. A full disk
(ENOSPC) while writing or syncing is files.disk-full.
"""

import errno
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import BinaryIO, Self

from horkos.config import FileKind, FilesSection
from horkos.durable import private_folder, remove, replace, sync_file
from horkos.files.errors import (
    FileRefused,
    disk_full,
    empty,
    format_refused,
    kind_left_out,
    too_large,
)
from horkos.files.formats import HEAD, TEXT, TextCheck, tell
from horkos.files.names import check_name
from horkos.logs import event


@dataclass(frozen=True, slots=True)
class Stored:
    """A file kept in the store."""

    sha256: str
    """Its SHA-256, 64 lowercase hex digits: its name in the store."""
    size: int
    kind: FileKind
    media_type: str
    """What it's served as: image/png, image/jpeg, image/gif, image/webp, application/pdf or
    text/plain; charset=utf-8."""
    name: str
    """The name it was sent with, cleaned (horkos.files.names). Never a path."""
    existed: bool
    """True when the same bytes were stored already, so nothing new was written."""


def refused(error: FileRefused, size: int) -> None:
    event("files.refused", f"Refused a file ({error.code}) after {size} bytes.",
          code=error.code, size=size)  # fmt: skip


class Upload:
    """A file being written: write each chunk, then finish(), inside a with-block."""

    def __init__(self, part: Path, file: BinaryIO, target: Callable[[str], Path], name: str,
                 settings: FilesSection) -> None:  # fmt: skip
        self.name, self.size, self._settings = name, 0, settings
        self._part, self._file, self._target, self._kept = part, file, target, False
        self._sha, self._head, self._text = hashlib.sha256(), b"", TextCheck()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None,
                 trace: TracebackType | None) -> None:  # fmt: skip
        self._file.close()
        if not self._kept:
            remove(self._part)
        if isinstance(error, FileRefused):
            refused(error, self.size)

    def _disk[T](self, action: Callable[[], T]) -> T:
        try:
            return action()
        except OSError as error:
            if error.errno == errno.ENOSPC:
                raise disk_full() from error
            raise

    def write(self, chunk: bytes) -> None:
        """Add `chunk`, the next bytes of the file, or refuse it past files.max_bytes."""
        self.size += len(chunk)
        if self.size > self._settings.max_bytes:
            raise too_large(self._settings.max_bytes)
        self._sha.update(chunk)
        self._head += chunk[: HEAD - len(self._head)]
        self._text.feed(chunk)
        self._disk(lambda: self._file.write(chunk))

    def finish(self) -> Stored:
        """Check the whole file, then keep it, or refuse it and keep nothing."""
        if self.size == 0:
            raise empty()
        self._text.feed(b"", final=True)
        kinds = self._settings.kinds
        found = tell(self._head, self._text)
        if isinstance(found, tuple):
            raise format_refused(found[0], kinds, found[1])
        if found.kind not in kinds:
            shown = found.name if found is TEXT else f"a {found.name}"
            raise kind_left_out(shown, found.kind, kinds)
        check_name(self.name, found)
        self._disk(lambda: sync_file(self._file))
        self._file.close()
        digest = self._sha.hexdigest()
        target = self._target(digest)
        existed = target.is_file()
        if existed:
            remove(self._part)
        else:
            private_folder(target.parent)
            self._disk(lambda: replace(self._part, target))
        self._kept = True
        event("files.stored", f"Kept a {found.kind} file, {digest[:12]}, {self.size} bytes"
              f"{', stored already' if existed else ''}.", sha256=digest[:12], size=self.size,
              kind=found.kind, existed=existed)  # fmt: skip
        return Stored(digest, self.size, found.kind, found.media_type, self.name, existed)
