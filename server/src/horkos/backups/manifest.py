"""The manifest: what a backup says about itself, written first in the archive, hashed last.

manifest.json holds the format, the Horkos that made it, when, the project, the ledger's numbers,
what's included, each other member's path, size and SHA-256, and from format 2 held_files: the
files held, and the SHA-256 of each recorded file left out as missing or damaged. Hashes, never
names: a hash says nothing a person typed. Its own SHA-256 is the last member, manifest.sha256, as
`sha256sum` writes it. manifest_read.py reads it back, format 1 and 2.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime

FORMAT = 2
"""The backup format this Horkos writes and reads. Raise it only with a reader for the old one:
format 1, from before backups held files, is still read (manifest_read.py)."""
SHA256 = re.compile(r"[0-9a-f]{64}")


class ManifestError(ValueError):
    """A manifest that can't be read: `newer` when its format is newer than this Horkos reads."""

    def __init__(self, what: str, newer: bool = False) -> None:
        super().__init__(what)
        self.newer = newer


@dataclass(frozen=True, slots=True)
class LedgerFacts:
    """A ledger's schema version and events: how many, the first and last seq, the last time."""

    schema_version: int
    events: int
    first_seq: int
    last_seq: int
    last_time: int | None
    """Microseconds since 1970-01-01 UTC, None when the ledger is empty."""


@dataclass(frozen=True, slots=True)
class ProjectFacts:
    """Which project: its id (`<slug>-<6 hex>`), name and config folder, each None if unknown."""

    id: str | None
    name: str | None
    config_folder: str | None


@dataclass(frozen=True, slots=True)
class FileEntry:
    path: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class HeldFiles:
    """The files a backup holds, by count and bytes, and the SHA-256 of each file its ledger
    records that it left out, sorted: missing from files/sha256/, or there with other bytes."""

    count: int
    bytes: int
    missing: tuple[str, ...] = ()
    damaged: tuple[str, ...] = ()

    @property
    def left_out(self) -> frozenset[str]:
        return frozenset(self.missing) | frozenset(self.damaged)


@dataclass(frozen=True, slots=True)
class Manifest:
    """What a backup holds, as manifest.json says. held_files is None in format 1: made before
    backups held files."""

    format: int
    horkos_version: str
    created: datetime
    project: ProjectFacts
    ledger: LedgerFacts
    includes_config: bool
    includes_logs: bool
    files: tuple[FileEntry, ...]
    held_files: HeldFiles | None = None
    by_path: dict[str, FileEntry] = field(init=False, repr=False, compare=False)
    """Each entry by its path, so finding one among a million members isn't a search."""

    def __post_init__(self) -> None:
        object.__setattr__(self, "by_path", {each.path: each for each in self.files})

    def to_bytes(self) -> bytes:
        """The manifest as written: JSON, keys sorted, UTF-8, one newline at the end."""
        data = {key: value for key, value in asdict(self).items() if key != "by_path"}
        data["created"] = self.created.isoformat().replace("+00:00", "Z")
        return (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()

    def entry(self, path: str) -> FileEntry | None:
        return self.by_path.get(path)


def digest_line(manifest: bytes) -> bytes:
    """manifest.sha256's whole text for `manifest`, as sha256sum writes it."""
    return f"{hashlib.sha256(manifest).hexdigest()}  manifest.json\n".encode()
