"""Count lines and find the hand-written files over the 500-line limit.

The limit is fixed. No option, setting or flag changes it.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from horkos.checks.files import read_file

MAX_LINES = 500

# A file whose first BINARY_SNIFF_BYTES bytes contain a NUL byte is binary and is not checked.
BINARY_SNIFF_BYTES = 8192


@dataclass(frozen=True, slots=True)
class Violation:
    """A file over the limit: its repo-relative path and its line count."""

    path: str
    lines: int


def is_binary(data: bytes) -> bool:
    """Return whether `data` looks binary: a NUL byte in its first 8,192 bytes."""
    return b"\0" in data[:BINARY_SNIFF_BYTES]


def count_lines(data: bytes) -> int:
    """Count the `\\n` bytes, plus one for a last line with no newline at the end.

    Bytes are counted, not characters, so a file in any encoding is counted the same way. A CRLF
    line ending is one line, because it holds one `\\n`.
    """
    count = data.count(b"\n")
    if data and not data.endswith(b"\n"):
        count += 1
    return count


def find_violations(
    root: Path,
    paths: Iterable[str],
    is_exempt: Callable[[str], bool],
) -> list[Violation]:
    """Return the files in `paths` over `MAX_LINES`, sorted by path.

    `paths` are repo-relative. Binary files and files for which `is_exempt` returns true are
    skipped.
    """
    violations: list[Violation] = []
    for path in sorted(paths):
        if is_exempt(path):
            continue
        data = read_file(root / path, path)
        if is_binary(data):
            continue
        lines = count_lines(data)
        if lines > MAX_LINES:
            violations.append(Violation(path, lines))
    return violations
