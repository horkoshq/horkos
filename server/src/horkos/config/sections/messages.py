"""The messages section: how message ids are shown, how long one message may be, and how many
files one may attach.

Every field has a default, so the section is optional. horkos.threads reads it; see
docs/reference/threads.md. The rule across sections, that messages.id_prefix isn't
rooms.id_prefix, is in HorkosConfig's validator (horkos.config.root). Strict ints refuse "10":
Strict() in Annotated with Field(ge=, le=), as the Pydantic 2.14 docs' strict mode page shows,
checked 15 Dec 2026: https://docs.pydantic.dev/2.14/concepts/strict_mode/
"""

import re
from typing import Annotated

from pydantic import AfterValidator, Field, Strict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel

PREFIX_SHAPE = re.compile(r"[A-Z][A-Z0-9]{0,5}")


def _check_prefix(value: str) -> str:
    if PREFIX_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "message_prefix",
            "{value} isn't a message id prefix. Use 1 to 6 capital letters or digits, starting "
            "with a letter, such as M or MSG.",
            {"value": value},
        )
    return value


MessagePrefix = Annotated[
    str,
    AfterValidator(_check_prefix),
    Field(
        json_schema_extra={
            "pattern": f"^{PREFIX_SHAPE.pattern}$",
            "patternErrorMessage": "1 to 6 capital letters or digits, starting with a letter, "
            "such as M or MSG.",
        }
    ),
]
MaxChars = Annotated[int, Strict(), Field(ge=100, le=200_000)]
MaxFiles = Annotated[int, Strict(), Field(ge=0, le=50)]


class MessagesSection(ConfigModel):
    """How messages are shown and limited: a message is one permanent post in one thread."""

    id_prefix: MessagePrefix = Field(default="M", examples=["M", "MSG"])
    """The letters before the number in every message id: M shows M-1042. 1 to 6 capital letters
    or digits, starting with a letter, and not the same as rooms.id_prefix, or R-3 could name a
    room or a message. It's display only: the number is the message's place in the ledger, so
    changing the prefix changes how every message is shown, old ones included."""

    max_chars: MaxChars = Field(default=20_000, examples=[20_000])
    """The longest message, in characters (code points), from 100 to 200000. The ledger takes at
    most 1 MiB per event, and a code point takes at most 4 bytes, so 200000 keeps every message
    well under it."""

    max_files: MaxFiles = Field(default=10, examples=[10])
    """The most files one message attaches, from 0 to 50; 0 turns attachments off. A message is
    read whole, and a page of up to 200 messages shows every attached file's record, so the
    ceiling keeps a page small enough to read at once."""
