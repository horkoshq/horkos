"""The three credentials' formats: a prefix that says what each is, then random URL-safe text.

    horkos_local_   + 43 characters   the access token: 32 random bytes, 256 bits
    horkos_code_    + 22 characters   a sign-in code: 16 random bytes, 128 bits
    horkos_session_ + 43 characters   a browser session: 32 random bytes, 256 bits

The prefix lets a person, the log filter and a secret scanner tell one from any other text: the
patterns below are in horkos.secrets.config_guard's TOKEN_FORMATS, so the log filter masks any
value that slips into a log line, and the config guard refuses one pasted into horkos.yaml.

Each is made by secrets.token_urlsafe(n), "a random URL-safe text string, containing nbytes random
bytes. The text is Base64 encoded", with no padding, so 32 bytes make 43 characters and 16 bytes
make 22. OWASP asks for at least 64 bits of entropy in a session id; these have 128 and 256.
The server never keeps a value: only its SHA-256 digest, which digest() makes, and compares
digests, all 32 bytes long, with hmac.compare_digest (horkos.access.sessions).
Sources, checked 13 Dec 2026: https://docs.python.org/3/library/secrets.html#secrets.token_urlsafe
and https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
"""

import hashlib
import re
import secrets
from typing import Literal

ACCESS_TOKEN = "access-token"  # noqa: S105 - a file name, never a token
"""The token file's name in the state folder. No backup ever holds it (horkos.backups.contents)."""

TOKEN_PREFIX = "horkos_local_"  # noqa: S105 - a prefix, never a token
CODE_PREFIX = "horkos_code_"
SESSION_PREFIX = "horkos_session_"
PREFIXES = (TOKEN_PREFIX, CODE_PREFIX, SESSION_PREFIX)

TOKEN_BYTES, CODE_BYTES, SESSION_BYTES = 32, 16, 32
TOKEN_LENGTH = len(TOKEN_PREFIX) + 43
"""An access token's length in characters: its prefix and 43 random ones."""

_TEXT = r"[A-Za-z0-9_\-]"
PATTERNS = tuple(rf"{prefix}{_TEXT}{{20,}}" for prefix in PREFIXES)
"""Each credential's pattern for TOKEN_FORMATS. Twenty characters or more, so a value cut short
in a copy is masked too."""
WHOLE_TOKEN = re.compile(rf"{TOKEN_PREFIX}{_TEXT}{{43}}")
"""A whole access token, and nothing else: what the token file must hold."""

type Kind = Literal["token", "code", "session"]


def new_access_token() -> str:
    """A new access token: 256 random bits."""
    return TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)


def new_sign_in_code() -> str:
    """A new sign-in code: 128 random bits. It lives 60 seconds and works once."""
    return CODE_PREFIX + secrets.token_urlsafe(CODE_BYTES)


def new_session_token() -> str:
    """A new browser session token: 256 random bits."""
    return SESSION_PREFIX + secrets.token_urlsafe(SESSION_BYTES)


def digest(value: str) -> bytes:
    """The SHA-256 digest of `value`: what the server keeps and compares, never the value."""
    return hashlib.sha256(value.encode("utf-8", "surrogatepass")).digest()


def carries_credential(text: str) -> bool:
    """Whether `text` holds anything shaped like one of the three, such as in a query string."""
    return any(prefix in text for prefix in PREFIXES)
