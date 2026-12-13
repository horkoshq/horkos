"""A backup's bytes: its name, and the gzip tar archive written in one pass.

The archive holds manifest.json first, then each member as the manifest lists it, then
manifest.sha256. Each member is hashed again as it streams in, and must match the hash taken when
it was copied, so a file that changed in between fails the backup rather than hide in it. Every
member is a regular file, mode 0600, with the manifest's time: nothing in it depends on who made
it or where.
"""

import hashlib
import io
import tarfile
from datetime import datetime
from itertools import count
from pathlib import Path
from typing import BinaryIO

from horkos.backups import disk
from horkos.backups.contents import DIGEST, MANIFEST, Member
from horkos.backups.errors import BackupError
from horkos.backups.manifest import Manifest, digest_line

SUFFIX = ".horkos-backup"


def name_for(folder: Path, prefix: str, created: datetime, encrypted: bool) -> str:
    """`<prefix>-20261213T153000Z.horkos-backup`, with -2, -3... if that's taken."""
    stem = f"{prefix}-{created:%Y%m%dT%H%M%SZ}"
    end = SUFFIX + (".age" if encrypted else "")
    found = folder.glob(f"*{stem}*") if folder.is_dir() else ()
    taken = {each.name.removeprefix(".").removesuffix(".partial") for each in found}
    if f"{stem}{end}" not in taken:
        return f"{stem}{end}"
    return next(f"{stem}-{n}{end}" for n in count(2) if f"{stem}-{n}{end}" not in taken)


def write_archive(file: BinaryIO, manifest: Manifest, members: list[Member]) -> None:
    """The archive: manifest first, each member hashed as it streams in, the digest last."""
    data, mtime = manifest.to_bytes(), int(manifest.created.timestamp())
    with tarfile.open(fileobj=file, mode="w|gz", compresslevel=6) as tar:
        _add(tar, MANIFEST, len(data), mtime, _Hashing(io.BytesIO(data)))
        for member in members:
            with member.path.open("rb") as source:
                hashing = _Hashing(source)
                _add(tar, member.name, member.size, mtime, hashing)
            if hashing.digest.hexdigest() != member.sha256:
                raise BackupError(
                    f"{member.name} changed while it was backed up.",
                    "try again. Nothing was changed.",
                    code="backup.failed",
                )
        line = digest_line(data)
        _add(tar, DIGEST, len(line), mtime, _Hashing(io.BytesIO(line)))


def _add(tar: tarfile.TarFile, name: str, size: int, mtime: int, source: "_Hashing") -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mtime, info.mode = size, mtime, 0o600
    tar.addfile(info, source)  # pyright: ignore[reportArgumentType]


class _Hashing:
    """A source read through SHA-256: the hash of exactly what went into the archive."""

    def __init__(self, source: BinaryIO) -> None:
        self.source, self.digest = source, hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        chunk = self.source.read(size)
        self.digest.update(chunk)
        return chunk


def send(path: Path, stdout: BinaryIO) -> None:
    with path.open("rb") as file:
        while chunk := file.read(disk.CHUNK):
            stdout.write(chunk)
    stdout.flush()
