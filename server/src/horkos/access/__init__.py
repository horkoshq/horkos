"""horkos.access: every call to the room server proves it comes from the operator.

The model in one sentence: when the server starts, it makes a new random password, the access
token, and saves it in a file only your user account can read. Anything that wants to use the
room must show it.

The three credentials, each sent the same way, as `Authorization: Bearer <value>`:

    access token   horkos_local_ + 43 characters, 256 bits    <state>/access-token, yours alone
                   the CLI, the desktop app and your scripts read it there; lives from one
                   server start to the next, or to horkos token rotate
    sign-in code   horkos_code_ + 22 characters, 128 bits     made by horkos open, sent to the
                   browser in the URL fragment (#code=), which browsers never send to a server;
                   60 seconds, one use
    session token  horkos_session_ + 43 characters, 256 bits  the browser's localStorage for
                   that exact origin, so that port only; until unused for
                   server.session_idle_hours, signed out, rotated or the server stops

The server keeps only SHA-256 digests, in memory, compared in constant time. No setting turns
the check off, lengthens the token's life past a start, or puts a credential in a URL. See
docs/adr/0009-local-access-token.md and docs/guides/signing-in.md. The server's side is the
access step (horkos.server.middleware.access); the CLI's is horkos.client. Import from here.
"""

import importlib
from typing import TYPE_CHECKING

from horkos.access.formats import (
    ACCESS_TOKEN,
    CODE_PREFIX,
    PATTERNS,
    SESSION_PREFIX,
    TOKEN_PREFIX,
    digest,
    new_access_token,
)

if TYPE_CHECKING:
    from horkos.access.checks import bearer, in_url
    from horkos.access.errors import (
        AccessError,
        CantWriteToken,
        TokenFileError,
        TokenMalformed,
        TokenMissing,
        TokenUnreadable,
        TokenUnsafe,
    )
    from horkos.access.refusals import RefusalLog, refusal
    from horkos.access.sessions import CODE_SECONDS, Sessions
    from horkos.access.token_file import read_token, remove_token, token_path, write_token
    from horkos.access.verdicts import Verdict

_LAZY = {
    "horkos.access.checks": ("bearer", "in_url"),
    "horkos.access.errors": ("AccessError", "CantWriteToken", "TokenFileError", "TokenMalformed",
                             "TokenMissing", "TokenUnreadable", "TokenUnsafe"),
    "horkos.access.refusals": ("RefusalLog", "refusal"),
    "horkos.access.sessions": ("CODE_SECONDS", "Sessions"),
    "horkos.access.verdicts": ("Verdict",),
    "horkos.access.token_file": ("read_token", "remove_token", "token_path", "write_token"),
}  # fmt: skip
"""The names loaded on first use. formats.py, which the config guard imports to mask these
credentials in every log, imports nothing of Horkos; the modules here import the state folder
and the logs, which import the config guard, so loading them eagerly would be a cycle."""


def __getattr__(name: str) -> object:
    for module, names in _LAZY.items():
        if name in names:
            return getattr(importlib.import_module(module), name)
    raise AttributeError(f"module 'horkos.access' has no attribute {name!r}")


__all__ = [
    "ACCESS_TOKEN",
    "CODE_PREFIX",
    "CODE_SECONDS",
    "PATTERNS",
    "SESSION_PREFIX",
    "TOKEN_PREFIX",
    "AccessError",
    "CantWriteToken",
    "RefusalLog",
    "Sessions",
    "TokenFileError",
    "TokenMalformed",
    "TokenMissing",
    "TokenUnreadable",
    "TokenUnsafe",
    "Verdict",
    "bearer",
    "digest",
    "in_url",
    "new_access_token",
    "read_token",
    "refusal",
    "remove_token",
    "token_path",
    "write_token",
]
