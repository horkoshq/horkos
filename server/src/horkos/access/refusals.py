"""Refusals: what each one says, and how they're logged without a flood filling the logs.

Each refusal's text names what was missing and the exact command that fixes it. It never says
whether a value was close and never echoes one. The first refusal for each client and reason is
logged in full as auth.refused; the rest are counted, and at most one auth.refused_summary a
minute gives the counts, so a script hammering the room with a stale token can't fill the disk.
"""

import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from horkos.logs.emit import event, one_line

GUIDE = "https://horkoshq.github.io/horkos/guides/signing-in/#scripts-and-curl"
SUMMARY_SECONDS = 60.0
MAX_CLIENTS = 4096
"""How many client and reason pairs are remembered before the memory starts again."""

type Reason = Literal["missing", "unknown", "expired", "in the URL", "token only"]


@dataclass(frozen=True, slots=True)
class Refusal:
    """What a refusal answers: status, catalogue code and the problem's text."""

    status: int
    code: str
    detail: str


def refusal(reason: Reason, idle_hours: int) -> Refusal:
    """The answer for `reason`, its text written here, never from the request."""
    if reason == "missing":
        return Refusal(401, "auth.missing", "This request needs the room's access token. The CLI "
                       "and desktop app send it for you. From a browser, run horkos open. From a "
                       f"script, see {GUIDE}.")  # fmt: skip
    if reason == "unknown":
        return Refusal(401, "auth.invalid", "The access token or session isn't this server's. The "
                       "server makes a new token each time it starts: run the command again, or "
                       "horkos open to sign the browser in again.")  # fmt: skip
    if reason == "expired":
        return Refusal(401, "auth.session-expired", f"This browser session ended after "
                       f"{idle_hours} hours unused. Run horkos open to sign in again.")  # fmt: skip
    if reason == "in the URL":
        return Refusal(400, "auth.in-url", "A credential goes in the Authorization header, never "
                       "in the address, where logs and browser history keep it. Send it as "
                       "Authorization: Bearer, and run horkos token rotate if it was "
                       "shared.")  # fmt: skip
    return Refusal(403, "auth.token-only", "Only the access token can do this, not a browser "
                   "session. Run the matching horkos command instead.")  # fmt: skip


class RefusalLog:
    """Logs refusals: the first per client and reason in full, then a summary a minute."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._seen: set[tuple[str, str]] = set()
        self._held: Counter[str] = Counter()
        self._last = clock()

    def record(self, reason: str, method: str, path: str, client: str) -> None:
        """Log one refusal, or count it for the next summary."""
        key = (client, reason)
        if key not in self._seen:
            if len(self._seen) >= MAX_CLIENTS:
                self._seen.clear()
            self._seen.add(key)
            method, path = one_line(method), one_line(path)
            event("auth.refused", f"Refused {method} {path} from {client}; credential: {reason}.",
                  reason=reason, method=method, path=path, client=client)  # fmt: skip
            return
        self._held[reason] += 1
        if self._clock() - self._last >= SUMMARY_SECONDS:
            counts, total = dict(self._held), self._held.total()
            event("auth.refused_summary", f"Refused {total} more requests in the last minute or "
                  "more; each client's first refusal is logged in full.", counts=counts,
                  total=total)  # fmt: skip
            self._held.clear()
            self._last = self._clock()
