"""backups.automatic: the schedule of automatic backups (P1.1-8), off until you turn it on.

How often, at what local time, where, how many are kept, and how they're encrypted when no one is
there to type a passphrase. horkos.backups.automatic reads it. See
docs/guides/automatic-backups.md.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, Strict, StrictBool, model_validator
from pydantic.config import JsonDict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.types import Duration, LocalPath

CLOCK_SHAPE = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")


def _check_clock(value: str) -> str:
    if CLOCK_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "clock_time",
            "{value} isn't a time of day. Write it as HH:MM in 24-hour time, in quotes, such as "
            '"03:30".',
            {"value": value},
        )
    return value


ClockTime = Annotated[
    str,
    AfterValidator(_check_clock),
    Field(
        json_schema_extra={
            "pattern": f"^{CLOCK_SHAPE.pattern}$",
            "patternErrorMessage": 'A time of day as HH:MM in 24-hour time, such as "03:30".',
        }
    ),
]
"""A local time of day, HH:MM in 24-hour time, such as 03:30."""

KeepLast = Annotated[int, Strict(), Field(ge=1, le=1000)]
KeepDays = Annotated[int, Strict(), Field(ge=1, le=3650)]
EncryptMode = Literal["keys", "passphrase", "none"]

AT_RULE_SCHEMA: JsonDict = {
    "anyOf": [
        {"properties": {"at": {"type": "null"}}},
        {"properties": {"every": {"pattern": "d$"}}},
    ]
}
"""AutomaticBackups._at_needs_days in JSON Schema: no at, or every in days."""


class AutomaticBackups(ConfigModel):
    """Backups Horkos makes on its own, on a schedule. Off until you turn it on: an automatic
    backup writes a copy of your whole room history to disk, on a schedule, forever, so where it
    goes, whether it's encrypted and how much disk it may use are your decisions."""

    enabled: StrictBool = Field(default=False, examples=[True])
    """Make backups on a schedule. Off by default, because where they go, whether they're
    encrypted and how much disk they use are your decisions: horkos backup auto enable turns it
    on and shows what it changes."""

    every: Duration = Field(default="1d", examples=["1d", "6h"])
    """How often a backup is made: a whole number of hours or days from 1h to 30d, such as 6h,
    1d or 7d."""

    at: ClockTime | None = Field(default=None, examples=["03:30"])
    """The local time of day to make it, as HH:MM in quotes, such as "03:30". Only when every is
    in whole days. Without it, a backup is made every interval after the last one."""

    folder: LocalPath | None = Field(default=None, examples=["/mnt/backup-disk/horkos"])
    """Where automatic backups go. Without it, backups.destination, or else the backups folder in
    the project's state folder. A folder you name is never created: if it's missing, as when a
    disk is unplugged, the backup waits for it."""

    keep_last: KeepLast = Field(default=7, examples=[7])
    """Keep the newest this many automatic backups, from 1 to 1000. The newest is always kept."""

    keep_days: KeepDays | None = Field(default=None, examples=[30])
    """Also keep every automatic backup younger than this many days, from 1 to 3650. Without it,
    only keep_last counts."""

    encrypt: EncryptMode | None = Field(default=None, examples=["keys"])
    """How automatic backups are encrypted: keys (to backups.encrypt_to), passphrase (the secret
    backup-passphrase, never a prompt) or none. Without it, keys when encrypt_to is set, else
    none."""

    with_logs: StrictBool = Field(default=False, examples=[True])
    """Include the log files, as horkos backup --with-logs does."""

    @model_validator(mode="after")
    def _at_needs_days(self) -> Self:
        if self.at is not None and not self.every.endswith("d"):
            raise PydanticCustomError(
                "at_needs_days",
                "at makes a backup at a time of day, so every must be in whole days, such as 1d "
                "or 7d, not {every}. Write every in days, or remove at.",
                {"every": self.every, "key_path": "backups.automatic.at"},
            )
        return self
