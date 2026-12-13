"""Check files against a SHA-256 manifest in the format `sha256sum` writes and `sha256sum -c` reads.

Each manifest line is `<64 hex digits>  <path>`: the digest, a space, a mode character (a space for
text mode, `*` for binary mode, which mean the same thing here) and a path relative to the
repository root, with `/` between directories. Files are always read as bytes, so the same file has
the same digest on Linux, macOS and Windows. Only the standard library is used.
"""

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath

from horkos.checks.files import READ_FIX, CheckError, ConfigError, UsageError, without_bom

# The `sha256sum` line: the digest, one space, the mode character, then the path.
_LINE = re.compile(r"(?P<digest>[0-9A-Fa-f]{64}) (?P<mode>[ *])(?P<path>.+)")

# The file a completeness check never asks to be listed, beside the manifest itself.
UNLISTED_README = "README.md"


class ManifestError(ConfigError):
    """A manifest that cannot be read, or a line in it that is not in the `sha256sum` format."""

    fix = "restore the manifest from git, or write it again with sha256sum."


@dataclass(frozen=True, slots=True)
class Entry:
    """One manifest line: the expected digest (lowercase), the repo-relative path and its line."""

    digest: str
    path: str
    line: int


class ProblemKind(StrEnum):
    """What is wrong with one file."""

    MISMATCH = "mismatch"
    MISSING = "missing"
    UNLISTED = "unlisted"


@dataclass(frozen=True, slots=True)
class Problem:
    """A file that fails the check. `expected` and `actual` are set for a mismatch only."""

    kind: ProblemKind
    path: str
    line: int | None = None
    expected: str | None = None
    actual: str | None = None


def _checked_path(raw: str, number: int) -> str:
    if "\\" in raw:
        raise ManifestError(f"line {number}: use / between directories, not \\: {raw}")
    path = PurePosixPath(raw)
    if path.is_absolute() or ".." in path.parts or raw != path.as_posix():
        raise ManifestError(f"line {number}: the path must be relative and normalised: {raw}")
    return raw


def parse_manifest(text: str) -> list[Entry]:
    """Return the entries of a manifest, in file order.

    Every line must match the format; a blank line, an escaped name (a line starting with `\\`),
    an absolute path, a path with `..` and a path listed twice are errors. A `\\r` before the
    newline is ignored, so a manifest checked out with Windows line endings still reads.
    """
    entries: list[Entry] = []
    seen: dict[str, int] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        match = _LINE.fullmatch(line.removesuffix("\r"))
        if match is None:
            raise ManifestError(f"line {number}: expected '<sha256>  <path>', got: {line!r}")
        path = _checked_path(match["path"], number)
        if path in seen:
            raise ManifestError(f"line {number}: {path} is already listed on line {seen[path]}")
        seen[path] = number
        entries.append(Entry(match["digest"].lower(), path, number))
    return entries


def load_manifest(root: Path, manifest: str) -> list[Entry]:
    """Read and parse the manifest at the repo-relative path `manifest`."""
    try:
        text = without_bom((root / manifest).read_bytes()).decode("utf-8")
    except FileNotFoundError as error:
        raise UsageError(
            f"no manifest at {manifest}",
            "give the path of an existing manifest, relative to the repository root.",
        ) from error
    except UnicodeDecodeError as error:
        raise ManifestError(f"{manifest} is not UTF-8 text") from error
    try:
        return parse_manifest(text)
    except ManifestError as error:
        raise ManifestError(f"{manifest} {error}") from error


def file_digest(path: Path, shown: str = "") -> str:
    """The SHA-256 of the file's bytes, in lowercase hex. Raises `CheckError` if unreadable."""
    try:
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    except OSError as error:
        name = shown or path.as_posix()
        raise CheckError(
            f"can't read {name}: {error.strerror or error}", READ_FIX, code="check.cant-read"
        ) from error


def check_entries(root: Path, entries: Iterable[Entry]) -> list[Problem]:
    """Return a problem for each listed file that is missing or whose digest differs."""
    problems: list[Problem] = []
    for entry in entries:
        target = root / entry.path
        if not target.is_file():
            problems.append(Problem(ProblemKind.MISSING, entry.path, entry.line))
            continue
        actual = file_digest(target, entry.path)
        if actual != entry.digest:
            problems.append(
                Problem(ProblemKind.MISMATCH, entry.path, entry.line, entry.digest, actual)
            )
    return problems


def _under(path: str, directory: str) -> bool:
    return directory == "" or path.startswith(f"{directory}/")


def find_unlisted(
    files: Sequence[str], directory: str, manifest: str, entries: Iterable[Entry]
) -> list[Problem]:
    """Return a problem for each file in `files` under `directory` that the manifest leaves out.

    `files` and `directory` are repo-relative. The manifest itself and `directory`/README.md are
    never asked to be listed.
    """
    listed = {entry.path for entry in entries}
    readme = f"{directory}/{UNLISTED_README}" if directory else UNLISTED_README
    exempt = {manifest, readme}
    return [
        Problem(ProblemKind.UNLISTED, path)
        for path in sorted(files)
        if _under(path, directory) and path not in listed and path not in exempt
    ]
