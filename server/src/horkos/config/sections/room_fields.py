"""The types of the rooms section's fields, each with its rule and the rule's schema form: here so
rooms.py holds the section and its rule across fields."""

import re
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, Strict
from pydantic_core import PydanticCustomError

PREFIX_SHAPE = re.compile(r"[A-Z][A-Z0-9]{0,5}")
TITLE_SHAPE = r"^(?:[^{}]|\{number\}|\{date\})+$"
BRACES = re.compile(r"\{[^{}]*\}?|\}")


def _check_prefix(value: str) -> str:
    if PREFIX_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "room_prefix",
            "{value} isn't a room id prefix. Use 1 to 6 capital letters or digits, starting with "
            "a letter, such as R or ROOM.",
            {"value": value},
        )
    return value


def _check_placeholders(value: str) -> str:
    for found in BRACES.findall(value):
        if found not in ("{number}", "{date}"):
            raise PydanticCustomError(
                "room_title_placeholder",
                "The default title holds {found}, which isn't a placeholder. Use {number} for "
                "the room's number and {date} for the day it opened, and no other braces.",
                {"found": found, "number": "{number}", "date": "{date}"},
            )
    return value


IdPrefix = Annotated[
    str,
    AfterValidator(_check_prefix),
    Field(
        json_schema_extra={
            "pattern": f"^{PREFIX_SHAPE.pattern}$",
            "patternErrorMessage": "1 to 6 capital letters or digits, starting with a letter, "
            "such as R or ROOM.",
        }
    ),
]
DefaultTitle = Annotated[
    str,
    AfterValidator(_check_placeholders),
    Field(
        json_schema_extra={
            "pattern": TITLE_SHAPE,
            "patternErrorMessage": "Text with {number} and {date} as the only placeholders, "
            "and no other braces, such as Room {number}.",
        }
    ),
]
TITLE_MOST = 200
TitleChars = Annotated[int, Strict(), Field(ge=10, le=TITLE_MOST)]
ReasonChars = Annotated[int, Strict(), Field(ge=20, le=2000)]
MaxActive = Annotated[int, Strict(), Field(ge=1)]
Change = Literal["pause", "resume", "end"]


def _check_once(changes: tuple[Change, ...]) -> tuple[Change, ...]:
    for change in changes:
        if changes.count(change) > 1:
            raise PydanticCustomError(
                "room_reason_twice",
                "reason_required lists {change} {count} times. List each change once.",
                {"change": change, "count": changes.count(change)},
            )
    return changes


ReasonRequired = Annotated[
    tuple[Change, ...],
    AfterValidator(_check_once),
    Field(json_schema_extra={"uniqueItems": True}),
]
