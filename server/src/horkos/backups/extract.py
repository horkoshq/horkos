"""Reading a backup's archive safely, in one pass: every member is checked before a byte of it is
written, and only into the folder the caller names.

Each member must be: a name a backup holds (contents.member_problem), a regular file, never a link,
a device, a folder, an absolute path or `..`, listed in the manifest, once, with that size and
SHA-256, within the size caps; manifest.json first and manifest.sha256 last, matching it. tarfile's
own `data` filter runs on each member too, as a second guard: it refuses absolute paths, paths
outside the destination, links outside it and special files (FilterError). Horkos writes each file
itself, new and owner-only, so it can hash it as it goes and never follows a link.

The archive is read as a stream ("r|"), never seeking, and to its very end, so gzip checks its
CRC and length, and nothing but tar's zero padding hides after the last member. It's read
through gzip and a counting layer under tarfile, so a decompression bomb stops at the caps: the
total, each member, and what tarfile may read between two members, which bounds a pax header
too. Sources, checked 13 Dec 2026, with the 3.12 page:
https://docs.python.org/3.13/library/tarfile.html#extraction-filters (data_filter; FilterError and
its subclasses; 3.12.11 and 3.13.4 normalize link targets)
"""

import gzip
import tarfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, cast

from horkos.backups import contents as c
from horkos.backups.errors import VerifyFailed
from horkos.backups.manifest import Manifest, ManifestError, digest_line
from horkos.backups.manifest_read import parse
from horkos.backups.members import Fail, check_member, copy_member, inside, read_member

HEADER_BUDGET = 1024 * 1024
"""The most tarfile may read between two members: a header, with any pax header, and padding."""
type Target = Callable[[str], Path | None]
"""Where to write a member, by its name, or None to check it without writing it."""


class Counting:
    """The archive's uncompressed bytes, counted: past a cap, the check size-caps fails."""

    def __init__(self, raw: BinaryIO, fail: Fail) -> None:
        self.raw, self.fail, self.total, self.budget = raw, fail, 0, -1

    def read(self, size: int = -1) -> bytes:
        data = self.raw.read(size)
        self.total += len(data)
        if self.budget >= 0:
            self.budget -= len(data)
            if self.budget < 0:
                raise self.fail("size-caps", "a header is larger than any backup writes.")
        if self.total > c.MAX_TOTAL + c.MAX_MANIFEST + HEADER_BUDGET:
            raise self.fail("size-caps", "it holds more than a backup can.")
        return data


@dataclass
class Walked:
    """What one pass found: the manifest, its bytes, and each member written, by name."""

    manifest: Manifest
    manifest_bytes: bytes
    written: dict[str, Path] = field(default_factory=dict[str, Path])


def walk(archive: Path, where: Path, target: Target) -> Walked:
    """Check every member of the gzip tar at `archive`, writing those `target` names, each inside
    `where`. Raises VerifyFailed naming the check that failed."""

    def fail(check: str, detail: str) -> VerifyFailed:
        return VerifyFailed(check, detail, str(archive))

    try:
        with archive.open("rb") as raw, gzip.GzipFile(fileobj=raw, mode="rb") as unzipped:
            counting = Counting(cast(BinaryIO, unzipped), fail)
            stream = cast(BinaryIO, counting)  # tarfile's stream mode only calls read().
            counting.budget = HEADER_BUDGET  # Opening reads the first header, pax and all.
            with tarfile.open(fileobj=stream, mode="r|") as tar:
                counting.budget = -1
                walked = _members(tar, counting, where, target, fail)
            counting.budget = HEADER_BUDGET  # Only tar's zero padding may follow its end.
            while chunk := counting.read(64 * 1024):  # To EOF, so gzip checks its CRC and size.
                if chunk.strip(b"\0"):
                    raise fail("archive", "it holds data after the archive's end.")
            return walked
    except (tarfile.TarError, EOFError, zlib.error, gzip.BadGzipFile) as error:
        raise fail("archive", f"it's truncated or isn't a gzip tar archive ({error}).") from error


def _next(tar: tarfile.TarFile, counting: Counting) -> tarfile.TarInfo | None:
    counting.budget = HEADER_BUDGET
    try:
        return tar.next()
    finally:
        counting.budget = -1


def _members(
    tar: tarfile.TarFile,
    counting: Counting,
    where: Path,
    target: Target,
    fail: Fail,
) -> Walked:
    first = _next(tar, counting)
    if first is None or first.name != c.MANIFEST or not first.isreg():
        raise fail("manifest", "manifest.json isn't the archive's first member.")
    if first.size > c.MAX_MANIFEST:
        raise fail("size-caps", "manifest.json is larger than any backup writes.")
    data = read_member(tar, first)
    try:
        walked = Walked(parse(data), data)
    except ManifestError as error:
        raise fail("format" if error.newer else "manifest", f"manifest.json {error}") from error
    seen: set[str] = set()
    digest = False
    while (member := _next(tar, counting)) is not None:
        if digest:
            raise fail("members", f"{member.name} comes after manifest.sha256, the last member.")
        check_member(member, where, walked.manifest, seen, fail)
        seen.add(member.name)
        if member.name == c.DIGEST:
            digest = True
            if read_member(tar, member) != digest_line(data):
                raise fail("manifest-hash", "manifest.json doesn't match manifest.sha256.")
            continue
        path = inside(where, target(member.name), member.name, fail)
        copy_member(tar, member, walked.manifest, path, fail)
        if path is not None:
            walked.written[member.name] = path
    if not digest:
        raise fail("manifest-hash", "manifest.sha256, the last member, is missing.")
    missing = [each.path for each in walked.manifest.files if each.path not in seen]
    if missing or c.LEDGER not in seen:
        raise fail("members", f"{(missing or [c.LEDGER])[0]} is missing.")
    return walked
