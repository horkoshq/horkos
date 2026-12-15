"""The messages section: how message ids are shown, and how long one message may be.

Every field has a default, so the section is optional. horkos.threads reads it; see
docs/reference/threads.md. The rule across sections, that messages.id_prefix isn't
rooms.id_prefix, is in HorkosConfig's validator (horkos.config.root).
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
