"""Sessions: the room's credentials as the running server keeps them, by digest, in memory only.

It holds the access token's SHA-256 digest, each sign-in code's with its expiry, and each browser
session's with when it was last used, never a value. A restart ends every code and session, on
purpose. check() compares the digest of what a request carries with hmac.compare_digest, which
"uses an approach designed to prevent timing analysis by avoiding content-based short circuiting
behaviour". Every digest is 32 bytes, so the one thing a timing could reveal, "the types and
lengths of a and b", is the same for every candidate. Sessions and codes are found by comparing
with each one in turn, never by a dictionary lookup on the value.

- A sign-in code lives 60 seconds and works once: start_session() spends it whether or not it's
  still valid, and a wrong code spends nothing else.
- A session ends when unused for `idle_hours`, when it signs out, when the token is rotated, or
  when the server stops. One that ended unused is remembered as expired, so its refusal says so.
- rotate() makes a new token, writes the token file, then ends every session: the old token and
  every session are refused from that moment.
Source, checked 13 Dec 2026: https://docs.python.org/3/library/hmac.html#hmac.compare_digest
"""

import hmac
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from horkos.access.formats import digest, new_access_token, new_session_token, new_sign_in_code
from horkos.access.token_file import write_token
from horkos.access.verdicts import Verdict, find, session_label
from horkos.logs.emit import event

CODE_SECONDS = 60
"""How long a sign-in code works."""
KEEP_EXPIRED = 256
"""How many sessions that ended unused are remembered, to say "expired" rather than "unknown"."""

type EndReason = Literal["signed out", "idle", "rotated", "stopped"]


class Sessions:
    """The access token, the sign-in codes and the browser sessions of one running server."""

    def __init__(
        self,
        token: str,
        *,
        idle_hours: int = 12,
        folder: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.idle_hours = idle_hours
        self.folder = folder  # The state folder whose token file rotate() rewrites; None in tests.
        self._token, self._clock = digest(token), clock
        self._codes: dict[bytes, float] = {}  # Digest: when it expires.
        self._live: dict[bytes, float] = {}  # Digest: when it was last used.
        self._expired: dict[bytes, None] = {}  # Sessions that ended unused, oldest first.

    def check(self, value: str) -> Verdict:
        """What `value` is: the access token, a live session (now marked used), an expired
        session, or unknown."""
        key = digest(value)
        if hmac.compare_digest(key, self._token):
            return Verdict("token", "token")
        self._expire()
        if (found := find(self._live, key)) is not None:
            self._live[found] = self._clock()
            return Verdict("session", session_label(found), found)
        return Verdict("expired" if find(self._expired, key) is not None else "unknown")

    def issue_code(self) -> str:
        """A new sign-in code, good once within CODE_SECONDS."""
        self._expire()
        code = new_sign_in_code()
        self._codes[digest(code)] = self._clock() + CODE_SECONDS
        event("auth.code_issued", f"Made a sign-in code that works once within {CODE_SECONDS} s.",
              expires_in=CODE_SECONDS)  # fmt: skip
        return code

    def start_session(self, code: str) -> str | None:
        """A new session for `code`, which is spent either way, or None when it isn't a code this
        server made in the last CODE_SECONDS, or was used already."""
        self._expire()  # Spends every code past its time.
        found = find(self._codes, digest(code))
        if found is None:
            return None
        del self._codes[found]
        session = new_session_token()
        key = digest(session)
        self._live[key] = self._clock()
        event("auth.session_started", f"A browser signed in as {session_label(key)}.",
              session=session_label(key))  # fmt: skip
        return session

    def end_session(self, key: bytes, reason: EndReason = "signed out") -> None:
        """End the session whose digest is `key`."""
        if self._live.pop(key, None) is not None:
            label = session_label(key)
            event("auth.session_ended", f"The session {label} ended: {reason}.", session=label,
                  reason=reason)  # fmt: skip

    def end_all(self, reason: EndReason) -> int:
        """End every session and spend every code. Returns how many sessions ended."""
        ended = list(self._live)
        for key in ended:
            self.end_session(key, reason)
        self._codes.clear()
        return len(ended)

    def rotate(self) -> int:
        """Make a new access token, write it to the token file, then end every session. Returns
        how many ended. Raises CantWriteToken, with the old token still in force."""
        token = new_access_token()
        if self.folder is not None:
            write_token(self.folder, token)
        self._token = digest(token)
        ended = self.end_all("rotated")
        event("auth.token_rotated", f"Made a new access token and ended {ended} sessions.",
              sessions_ended=ended)  # fmt: skip
        return ended

    def __len__(self) -> int:
        """How many browser sessions are open."""
        self._expire()
        return len(self._live)

    def _expire(self) -> None:
        """Spend the codes past their time, and end the sessions unused for idle_hours."""
        now = self._clock()
        self._codes = {key: until for key, until in self._codes.items() if until >= now}
        idle = [key for key, used in self._live.items() if now - used > self.idle_hours * 3600]
        for key in idle:
            self.end_session(key, "idle")
            self._expired[key] = None
        while len(self._expired) > KEEP_EXPIRED:
            del self._expired[next(iter(self._expired))]
