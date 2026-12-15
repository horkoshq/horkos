"""Reading a manifest back: strict, and for every format this Horkos reads.

parse() is strict: a missing field or a wrong type is an error, never a guess. Format 2 holds
held_files; format 1, from before backups held files, reads as a manifest whose held_files is
None. A newer format is told apart, so the refusal can say to update Horkos.
"""

import json
from datetime import UTC, datetime
from typing import Any

from horkos.backups.manifest import (
    FORMAT,
    SHA256,
    FileEntry,
    HeldFiles,
    LedgerFacts,
    Manifest,
    ManifestError,
    ProjectFacts,
)

KINDS = {int: "a number, 0 or more", str: "a string", bool: "true or false", list: "a list"}
READS = (1, FORMAT)
"""Every format parse reads: 1, made before backups held files, and this one."""


def parse(data: bytes) -> Manifest:
    """The manifest in `data`. Raises ManifestError for anything not exactly as written."""
    try:
        found = _object(json.loads(data.decode("utf-8")), "the manifest")
        version = _get(found, "format", int)
        if version > FORMAT:
            raise ManifestError(
                f"it's format {version}; this Horkos reads 1 to {FORMAT}.", newer=True
            )
        if version not in READS:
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
            None if version == 1 else _held(_object(_get(found, "held_files", dict), "held_files")),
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


def _held(data: dict[str, Any]) -> HeldFiles:
    hashes = {key: _get(data, key, list) for key in ("missing", "damaged")}
    for key, found in hashes.items():
        if any(type(each) is not str or SHA256.fullmatch(each) is None for each in found):
            raise ManifestError(f"held_files.{key} holds something that isn't a SHA-256.")
    count, size = _get(data, "count", int), _get(data, "bytes", int)
    return HeldFiles(count, size, tuple(hashes["missing"]), tuple(hashes["damaged"]))
