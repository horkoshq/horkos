"""A fingerprint of a file's content as read, so a change is never written over an edit someone
made since: the stale check compares the fingerprint taken when the change was planned with one
taken just before writing."""

import hashlib
from pathlib import Path

ABSENT = "absent"
"""The fingerprint of a file that isn't there."""


def fingerprint(data: bytes | None) -> str:
    """`data`'s SHA-256, as sha256:<hex>, or ABSENT for None: no file."""
    return ABSENT if data is None else f"sha256:{hashlib.sha256(data).hexdigest()}"


def read_bytes(path: Path) -> bytes | None:
    """The file's bytes, or None when there's no file at `path`. Other errors pass through."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def read_fingerprint(path: Path) -> str:
    """The fingerprint of the file at `path` as it is now."""
    return fingerprint(read_bytes(path))
