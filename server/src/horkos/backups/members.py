"""The checks on one member of a backup's archive, and how its bytes are read or written.

check_member runs before a byte of the member is read: its name, its type (with tarfile's own
data filter as a second guard), that the manifest lists it once, and the size caps. copy_member
streams it through SHA-256, into a new owner-only file or nowhere, and removes that file when the
hash doesn't match. inside keeps every write in the folder the caller named.
"""

import hashlib
import tarfile
from collections.abc import Callable
from pathlib import Path

from horkos.backups import contents as c
from horkos.backups.disk import CHUNK, new_private, remove, sync_file
from horkos.backups.errors import VerifyFailed
from horkos.backups.manifest import Manifest, digest_line

type Fail = Callable[[str, str], VerifyFailed]
"""Makes the VerifyFailed for a check's name and what was wrong."""


def check_member(
    member: tarfile.TarInfo,
    where: Path,
    manifest: Manifest,
    seen: set[str],
    fail: Fail,
) -> None:
    name = member.name
    if (problem := c.member_problem(name)) is not None or name == c.MANIFEST:
        raise fail("member-names", f"{name!r} is unexpected: {problem or 'it comes twice'}.")
    if not member.isreg():
        raise fail("member-types", f"{name} isn't a regular file: links and devices are refused.")
    try:
        tarfile.data_filter(member, str(where))
    except tarfile.FilterError as error:
        raise fail("member-types", f"tarfile's data filter refused {name}: {error}.") from error
    if name in seen:
        raise fail("members", f"{name} comes twice.")
    entry = manifest.entry(name)
    if name != c.DIGEST and entry is None:
        raise fail("members", f"{name} isn't listed in the manifest.")
    cap = len(digest_line(b"")) if name == c.DIGEST else c.MAX_MEMBER  # The digest's exact size.
    if member.size > cap or len(seen) >= c.MAX_MEMBERS:
        raise fail("size-caps", f"{name} is larger than any backup writes.")
    if entry is not None and entry.size != member.size:
        raise fail("members", f"{name} is {member.size} bytes; the manifest says {entry.size}.")


def read_member(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    found = tar.extractfile(member)
    return found.read() if found is not None else b""


def copy_member(
    tar: tarfile.TarFile,
    member: tarfile.TarInfo,
    manifest: Manifest,
    path: Path | None,
    fail: Fail,
) -> None:
    """Stream `member` through SHA-256 into `path`, or nowhere, and check its hash."""
    source, digest = tar.extractfile(member), hashlib.sha256()
    assert source is not None  # noqa: S101 - _check let only regular files through.
    writer = None
    if path is not None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        writer = new_private(path)
    try:
        while chunk := source.read(CHUNK):
            digest.update(chunk)
            if writer is not None:
                writer.write(chunk)
        if writer is not None:
            sync_file(writer)
    finally:
        if writer is not None:
            writer.close()
    entry = manifest.entry(member.name)
    if entry is not None and digest.hexdigest() != entry.sha256:
        if path is not None:
            remove(path)  # Never leave a file that failed its check.
        raise fail("members", f"the SHA-256 of {member.name} doesn't match the manifest.")


def inside(where: Path, path: Path | None, name: str, fail: Fail) -> Path | None:
    """`path`, once it's sure to be inside `where`: nothing is ever written outside it."""
    if path is not None and not path.resolve().is_relative_to(where.resolve()):
        raise fail("member-names", f"{name} would be written outside {where}.")
    return path
