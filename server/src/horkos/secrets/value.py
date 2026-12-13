"""SecretValue: a secret's text, wrapped so that it never prints by accident.

The leak it prevents: a secret written into a log line, an error message, a traceback, a
`--json` document or a pickle because some code printed or serialized the object holding it.
`str()`, `repr()` and a plain f-string give `SecretValue(****)`. A format spec, pickling,
copying and `json.dumps` raise. Two SecretValues compare in constant time, so a comparison
doesn't time out how much of a guess was right. The one way to get the text is `.reveal()`,
named so a reviewer can search for every place that does.

What it can't do: Python can't wipe a string from memory. The text stays in the process until
the garbage collector frees it, and a memory dump or a debugger attached as the same user can
read it. SecretValue prevents accidental printing, not a memory dump.
"""

import hmac
from collections import deque
from typing import Any, NoReturn, final

MASK = "SecretValue(****)"
REVEALED_LIMIT = 256
"""How many revealed values a process remembers for redaction (P1.3-4); the oldest go first."""

_revealed: deque["SecretValue"] = deque(maxlen=REVEALED_LIMIT)


@final
class SecretValue:
    """A secret's text. Never printed: see the module docstring."""

    __slots__ = ("__text",)

    def __init__(self, text: str) -> None:
        if not isinstance(text, str):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise TypeError("a SecretValue holds text")
        self.__text = text

    def reveal(self) -> str:
        """The text, for the one call that needs it, such as an HTTP header. Each reveal is
        remembered (see `revealed_values`), so redaction can scrub it from what's written."""
        if not any(each is self or each == self for each in _revealed):
            _revealed.append(self)
        return self.__text

    def __str__(self) -> str:
        return MASK

    def __repr__(self) -> str:
        return MASK

    def __format__(self, spec: str) -> str:
        # A spec such as `:>40` or `:.4` would pad or cut the mask, or, in code that once held a
        # str, the secret: refuse it rather than guess.
        if spec:
            raise TypeError("a SecretValue can't be formatted with a format spec")
        return MASK

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SecretValue):
            return NotImplemented
        return hmac.compare_digest(self.__text.encode(), other.__text.encode())

    __hash__ = None  # type: ignore[assignment]  # A hash is a fingerprint of the text.

    def __reduce_ex__(self, protocol: Any) -> NoReturn:
        raise TypeError("a SecretValue can't be pickled or copied")

    def __getstate__(self) -> NoReturn:
        raise TypeError("a SecretValue can't be pickled or copied")


def revealed_values() -> list[SecretValue]:
    """The values revealed so far in this process, oldest first, at most REVEALED_LIMIT.

    The hook for redaction (P1.3-4), which scrubs them from the ledger, transcripts and logs.
    """
    return list(_revealed)
