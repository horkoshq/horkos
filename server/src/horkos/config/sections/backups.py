"""The backups section: where horkos backup writes, and the age keys it encrypts to by default.

A backup holds the room's whole history, so this section names only where it goes and who can read
it: public keys, never a passphrase or a private key, which come from the secrets store or the
person running the command. P1.1-8 adds the schedule of automatic backups to this same section.
See docs/guides/backups.md.
"""

import re
from typing import Annotated

from pydantic import AfterValidator, Field
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.types import LocalPath

BECH32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
"""The Bech32 alphabet: the characters after an age key's last 1."""
RECIPIENT_SHAPE = re.compile(rf"age1(?:[a-z0-9]*1)?[{BECH32}]{{58,4000}}")
"""An age public key, in lowercase Bech32: an X25519 key, age1 and 58 characters, or a longer one
such as a post-quantum age1pq1 key. The age CLI checks the rest when it encrypts."""


def _check_recipient(value: str) -> str:
    if RECIPIENT_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "age_recipient",
            "{value} isn't an age public key. Copy the line age-keygen prints as Public key, "
            "which starts with age1, such as age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn"
            "9aqmcac8p. Never put a private key, AGE-SECRET-KEY-1..., here.",
            {"value": value if value.startswith("age1") else "That value"},
        )
    return value


AgeRecipient = Annotated[
    str,
    AfterValidator(_check_recipient),
    Field(
        json_schema_extra={
            "pattern": f"^{RECIPIENT_SHAPE.pattern}$",
            "patternErrorMessage": "An age public key in lowercase, starting with age1, as "
            "age-keygen prints it.",
        }
    ),
]
"""An age public key, such as age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn9aqmcac8p."""


class BackupsSection(ConfigModel):
    """Where horkos backup writes the backups it makes, and who they're encrypted to by default."""

    destination: LocalPath | None = Field(default=None, examples=["/mnt/backup-disk/horkos"])
    """The folder horkos backup writes to when --output isn't given, read from the folder holding
    horkos.yaml, with ~ as your home folder. Without it, the backups folder in the project's state
    folder. Keep copies on another disk too: a backup on the same disk doesn't survive that
    disk."""

    encrypt_to: tuple[AgeRecipient, ...] = Field(
        default=(),
        examples=[["age1ql3z7hjy54pw3hyww5ayyfg7zqgvc7w3j2elw8zmrj2kg5sfn9aqmcac8p"]],
    )
    """The age public keys every backup is encrypted to, the one a restore makes first included,
    so making one needs nothing secret. Keep the matching private key offline: you need it to
    restore. Empty, backups are encrypted only when you ask with --encrypt or --to."""
