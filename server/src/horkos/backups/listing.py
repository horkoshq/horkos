"""The backups in some folders, newest first, read without decrypting anything.

For a plain backup only its manifest is read, the archive's first member, through the same
header budget as verify: when it was made, the project's id and how many events. An encrypted
one can't be read without its key, so its time comes from its name, and its event count is
unknown. The project column is the name's prefix for both, so the two read the same: the
project's slug, without the -auto of an automatic backup. The kind column, manual, automatic or
pre-restore, comes from the name too (archive.kind_of).
list_backups can verify each too, through a function that gives a backup's keys.
"""

import gzip
import tarfile
import tempfile
import zlib
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO, cast

from horkos.backups import disk
from horkos.backups.archive import AUTOMATIC, SUFFIX, kind_of
from horkos.backups.contents import MANIFEST, MAX_MANIFEST
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError, VerifyFailed
from horkos.backups.extract import HEADER_BUDGET, Counting
from horkos.backups.manifest import Manifest, ManifestError
from horkos.backups.manifest_read import parse
from horkos.backups.verify import verify_backup
from horkos.output import JsonValue

type KeysFor = Callable[[Path], Keys | None]


def list_backups(
    folders: list[Path], keys_for: KeysFor | None = None
) -> list[dict[str, JsonValue]]:
    """Each backup in `folders`, newest first; verified too when `keys_for` is given."""
    rows = [
        row(path, None if keys_for is None else check(path, keys_for))
        for path in found_backups(folders)
    ]
    return sorted(rows, key=lambda each: str(each["created"] or ""), reverse=True)


def check(path: Path, keys_for: KeysFor) -> str:
    """verify's result in a word or two: passed, failed <check>, or why it couldn't run."""
    work = disk.work_folder(Path(tempfile.gettempdir()))
    try:
        verify_backup(path, keys_for(path), work)
        return "passed"
    except VerifyFailed as error:
        return f"failed {error.check}"
    except BackupError as error:
        return "needs its key" if error.code == "backup.encrypted-needs-key" else error.code
    finally:
        disk.remove_tree(work)


def peek(path: Path) -> Manifest | None:
    """The manifest of the plain backup at `path`, read from its first member, or None."""

    def refuse(check: str, detail: str) -> VerifyFailed:
        return VerifyFailed(check, detail, str(path))

    try:
        with path.open("rb") as raw, gzip.GzipFile(fileobj=raw) as unzipped:
            counting = Counting(cast(BinaryIO, unzipped), refuse)
            counting.budget = HEADER_BUDGET + MAX_MANIFEST
            with tarfile.open(fileobj=cast(BinaryIO, counting), mode="r|") as tar:
                first = tar.next()
                if first is None or first.name != MANIFEST or not 0 < first.size <= MAX_MANIFEST:
                    return None
                data = tar.extractfile(first)
                return parse(data.read()) if data is not None else None
    except (OSError, EOFError, zlib.error, tarfile.TarError, ManifestError, VerifyFailed):
        return None


def found_backups(folders: list[Path]) -> list[Path]:
    """Every backup file in `folders`, once each, even when two of them are one folder named two
    ways, such as through `..` or a link."""
    seen: dict[Path, None] = {}
    for folder in (each.resolve() for each in folders):
        if folder.is_dir():
            for each in sorted(folder.iterdir()):
                if each.is_file() and each.name.endswith((SUFFIX, SUFFIX + ".age")):
                    seen.setdefault(each, None)
    return list(seen)


def from_name(path: Path) -> tuple[datetime | None, str]:
    """The time and project a backup's name gives: <project>-20261213T153000Z.horkos-backup."""
    stem = path.name.removesuffix(".age").removesuffix(SUFFIX)
    project, _, stamp = stem.rpartition("-")
    try:
        return datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC), project
    except ValueError:
        project, _, stamp = project.rpartition("-")  # A -2 after the time.
        try:
            return datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC), project
        except ValueError:
            return None, stem


def row(path: Path, check: str | None) -> dict[str, JsonValue]:
    manifest = None if path.name.endswith(".age") else peek(path)
    when, project = from_name(path)
    if manifest is not None:
        when = manifest.created
    kind = kind_of(path.name)
    if kind == "automatic":
        project = project.removesuffix(f"-{AUTOMATIC}")
    return {
        "path": str(path),
        "created": when.isoformat() if when else None,
        "project": project,
        "kind": kind,
        "project_id": manifest.project.id if manifest else None,
        "events": manifest.ledger.events if manifest else None,
        "size": path.stat().st_size,
        "encrypted": path.name.endswith(".age"),
        "verified": check,
    }
