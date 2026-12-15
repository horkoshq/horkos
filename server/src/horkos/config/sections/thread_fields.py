"""The types of the threads section's fields, each with its rule and the rule's schema form: here so
threads.py holds the section and its rule across fields.

A tag is lowercase ASCII words joined by single hyphens, 1 to 24 characters: the shape is
horkos.text_rules.WORDS, the one horkos.threads checks a tag against too.
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, Field, Strict
from pydantic_core import PydanticCustomError

from horkos.text_rules import TAG_MAX_CHARS, WORDS


def _check_tag(value: str) -> str:
    if WORDS.fullmatch(value) is None or len(value) > TAG_MAX_CHARS:
        raise PydanticCustomError(
            "thread_tag",
            "{value} isn't a tag. Use lowercase letters and digits in words joined by single "
            "hyphens, 1 to 24 characters, such as backend or release-2.",
            {"value": value[:40]},
        )
    return value


def _check_once[T](values: tuple[T, ...]) -> tuple[T, ...]:
    for value in values:
        if values.count(value) > 1:
            raise PydanticCustomError(
                "thread_listed_twice",
                "{value} is listed {count} times. List each one once.",
                {"value": str(value), "count": values.count(value)},
            )
    return values


Tag = Annotated[
    str,
    AfterValidator(_check_tag),
    Field(
        json_schema_extra={
            "pattern": f"^{WORDS.pattern}$",
            "maxLength": TAG_MAX_CHARS,
            "patternErrorMessage": "Lowercase letters and digits in words joined by single "
            "hyphens, such as backend or release-2.",
        }
    ),
]
Tags = Annotated[
    tuple[Tag, ...], AfterValidator(_check_once), Field(json_schema_extra={"uniqueItems": True})
]
IdChars = Annotated[int, Strict(), Field(ge=8, le=64)]
MaxOpen = Annotated[int, Strict(), Field(ge=1)]
MaxTags = Annotated[int, Strict(), Field(ge=0, le=32)]
Change = Literal["complete", "reopen"]
ReasonRequired = Annotated[
    tuple[Change, ...], AfterValidator(_check_once), Field(json_schema_extra={"uniqueItems": True})
]
