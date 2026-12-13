"""The manifest: what a backup says about itself, written first in the archive, hashed last.

manifest.json holds the format, the Horkos that made it, when, the project, the ledger's numbers,
what's included, and each other member's path, size and SHA-256. Its own SHA-256 is the last
member, manifest.sha256, as `sha256sum` writes it. parse() is strict: a missing field or a wrong
type is an error, never a guess. A newer format is told apart, so the refusal can say to update.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

FORMAT = 1
"""The backup format this Horkos writes and reads. Raise it only with a reader for the old one."""
SHA256 = re.compile(r"[0-9a-f]{64}")
KINDS = {int: "a number, 0 or more", str: "a string", bool: "true or false", list: "a list"}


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
class Manifest:
    """What a backup holds, as manifest.json says."""

    format: int
    horkos_version: str
    created: datetime
    project: ProjectFacts
    ledger: LedgerFacts
    includes_config: bool
    includes_logs: bool
    files: tuple[FileEntry, ...]

    def to_bytes(self) -> bytes:
        """The manifest as written: JSON, keys sorted, UTF-8, one newline at the end."""
        data = asdict(self) | {"created": self.created.isoformat().replace("+00:00", "Z")}
        return (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()

    def entry(self, path: str) -> FileEntry | None:
        return next((each for each in self.files if each.path == path), None)


def digest_line(manifest: bytes) -> bytes:
    """manifest.sha256's whole text for `manifest`, as sha256sum writes it."""
    return f"{hashlib.sha256(manifest).hexdigest()}  manifest.json\n".encode()


def parse(data: bytes) -> Manifest:
    """The manifest in `data`. Raises ManifestError for anything not exactly as written."""
    try:
        found = _object(json.loads(data.decode("utf-8")), "the manifest")
        version = _get(found, "format", int)
        if version > FORMAT:
            raise ManifestError(f"it's format {version}; this Horkos reads {FORMAT}.", newer=True)
        if version != FORMAT:
            raise ManifestError(f"format {version} isn't a backup format.")
        created = datetime.fromisoformat(_get(found, "created", str))
        if created.tzinfo is None:
            raise ManifestError("its created time has no time zone.")
        project = _object(_get(found, "project", dict), "project")
        ledger = _object(_get(found, "ledger", dict), "ledger")
        files = [_file(each) for each in _get(found, "files", list)]
        return Manifest(
            version,
            _get(found, "horkos_version", str),
            created.astimezone(UTC),
            ProjectFacts(
                _get(project, "id", str, None),
                _get(project, "name", str, None),
                _get(project, "config_folder", str, None),
            ),
            LedgerFacts(
                _get(ledger, "schema_version", int),
                _get(ledger, "events", int),
                _get(ledger, "first_seq", int),
                _get(ledger, "last_seq", int),
                _get(ledger, "last_time", int, None),
            ),
            _get(found, "includes_config", bool),
            _get(found, "includes_logs", bool),
            tuple(files),
        )
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        if isinstance(error, ManifestError):
            raise
        if type(error) is ValueError:  # Only fromisoformat raises a plain one.
            raise ManifestError(f"its created time isn't a time: {error}.") from error
        raise ManifestError(f"it isn't valid JSON: {error}.") from error


def _get(data: dict[str, Any], key: str, kind: type, *also: None) -> Any:
    """`data[key]`, which must be of `kind` (never a bool for int), or None when `also` allows."""
    value = data.get(key)
    if value is None and also and key in data:
        return None
    if type(value) is not kind or (isinstance(value, int) and value < 0):
        raise ManifestError(f"{key} is missing or isn't {KINDS.get(kind, 'an object')}.")
    return value


def _object(data: object, what: str) -> dict[str, Any]:
    if type(data) is not dict:
        raise ManifestError(f"{what} isn't a JSON object.")
    return data  # pyright: ignore[reportUnknownVariableType]


def _file(data: object) -> FileEntry:
    entry = _object(data, "an entry of files")
    path, size, sha = _get(entry, "path", str), _get(entry, "size", int), _get(entry, "sha256", str)
    if SHA256.fullmatch(sha) is None:
        raise ManifestError(f"the SHA-256 of {path} isn't 64 lowercase hex digits.")
    return FileEntry(path, size, sha)
