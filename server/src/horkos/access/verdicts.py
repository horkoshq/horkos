"""Verdicts: what a credential turned out to be, and how a session is named in the logs.

find() compares a digest with each candidate in turn with hmac.compare_digest, never with a
dictionary lookup on the value, so the time taken doesn't depend on how much of it matched.
Source, checked 13 Dec 2026: https://docs.python.org/3/library/hmac.html#hmac.compare_digest
"""

import hmac
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

type Outcome = Literal["token", "session", "unknown", "expired"]


@dataclass(frozen=True, slots=True)
class Verdict:
    """What a credential turned out to be: the access token, a live session, or neither."""

    kind: Outcome
    label: str = "none"
    """What the access log says acted: "token", "session:<8 hex of its digest>" or "none"."""
    key: bytes = b""
    """A session's digest, for signing it out."""

    @property
    def accepted(self) -> bool:
        return self.kind in ("token", "session")


def session_label(key: bytes) -> str:
    """A session's name in the logs: the first 8 hex digits of its digest, never its value."""
    return f"session:{key.hex()[:8]}"


def find(keys: Iterable[bytes], key: bytes) -> bytes | None:
    """The one of `keys` equal to `key`, each compared in constant time."""
    found = None
    for each in keys:
        if hmac.compare_digest(each, key):
            found = each
    return found
