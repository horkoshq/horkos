"""The rooms section: how rooms are named, how long their text may be, how many can be active at
once, whether the first one opens by itself, and which changes need a reason.

Every field has a default, so the section is optional. horkos.rooms reads it; see
docs/reference/rooms.md. The one rule across fields, that the default title always fits
title_max_chars, fills the title in with the text rules of horkos.rooms.text, the same ones a
room's title is held to.
"""

from typing import Self

from pydantic import Field, StrictBool, model_validator
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.sections.room_fields import (
    TITLE_MOST,
    DefaultTitle,
    IdPrefix,
    MaxActive,
    ReasonChars,
    ReasonRequired,
    TitleChars,
)


class RoomsSection(ConfigModel):
    """How rooms are named and limited: a room is one stretch of work between you and your
    agents, from the moment you open it to the moment you end it."""

    id_prefix: IdPrefix = Field(default="R", examples=["R", "ROOM"])
    """The letters before the number in every room id: R makes R-1, R-2 and so on. 1 to 6
    capital letters or digits, starting with a letter. Changing it names new rooms only: old
    rooms keep their ids, and both still work. From P1.6-1, asks, units and turns have prefixes
    too, and no two kinds may share one."""

    default_title: DefaultTitle = Field(default="Room {number}", examples=["Room {number}"])
    """The title of a room opened without one. {number} is the room's number, and {date} the day
    it was opened, in the server's local time, as YYYY-MM-DD. The title is filled in once, when
    the room is made: changing this never retitles old rooms."""

    title_max_chars: TitleChars = Field(default=80, examples=[80])
    """The longest title, in characters, from 10 to 200."""

    reason_max_chars: ReasonChars = Field(default=500, examples=[500])
    """The longest reason for a change, in characters, from 20 to 2000."""

    max_active: MaxActive = Field(default=1, examples=[2])
    """How many rooms can be active at once, at least 1. From P1.8, each active room runs a
    session for every agent, so this keeps seats, rate limits and cost in hand. Opening an
    active room or resuming one beyond it is refused. Lowering it never pauses a room: the
    server warns at start when more are active than it allows."""

    start_with_one: StrictBool = Field(default=True, examples=[False])
    """Open the first room, titled from default_title, when the server first starts. It happens
    once per ledger, ever: ending every room never brings it back. Set it to false to open rooms
    yourself."""

    reason_required: ReasonRequired = Field(default=("end",), examples=[["pause", "end"]])
    """The changes that must give a reason: any of pause, resume and end, each listed once.
    A reason is always allowed, and always recorded when given."""

    @model_validator(mode="after")
    def _default_title_fits(self) -> Self:
        """The default title, filled in with the longest number there can be, must be a title
        the room accepts. Imported here, not at the top: horkos.rooms reads horkos.config."""
        from horkos.rooms.text import TextError, clean_title, code_point, longest_default
        from horkos.rooms.text import refused_character as refused

        longest = longest_default(self.default_title)
        if (char := refused(longest)) is not None:
            raise PydanticCustomError(
                "room_title_character",
                "default_title holds {char}, a control character no room title may hold. "
                "Remove it.",
                {"char": code_point(char), "key_path": "rooms.default_title"},
            )
        try:
            clean_title(longest, self.title_max_chars)
        except TextError:
            length = len(" ".join(longest.split()))
            fix = f", or raise title_max_chars to {length}" if length <= TITLE_MOST else ""
            raise PydanticCustomError(
                "room_title_too_long",
                "default_title makes a title of {length} characters for a room with a 19-digit "
                "number, but title_max_chars is {max}. Shorten default_title{fix}.",
                {"length": length, "max": self.title_max_chars, "fix": fix,
                 "key_path": "rooms.default_title"},
            ) from None  # fmt: skip
        return self
