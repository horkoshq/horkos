"""Field types that more than one section of horkos.yaml uses.

A type moves here when a second section needs it. Until then, it stays in its section's file.
"""

import re
import unicodedata
from typing import Annotated

from pydantic import AfterValidator, StringConstraints
from pydantic_core import PydanticCustomError

IDENTIFIER_SHAPE = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
"""A letter, then letters and digits, in groups joined by single hyphens."""


def _check_identifier(value: str) -> str:
    if IDENTIFIER_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "identifier",
            "{value} isn't a valid id. Use lowercase letters, digits and single hyphens, "
            "starting with a letter, such as dana or reviewer-2.",
            {"value": value},
        )
    return value


def _check_no_control_characters(value: str) -> str:
    if any(unicodedata.category(character) == "Cc" for character in value):
        raise PydanticCustomError(
            "control_character",
            "Names can't hold control characters, such as tabs or line breaks. Remove them.",
        )
    return value


Identifier = Annotated[
    str, StringConstraints(min_length=1, max_length=32), AfterValidator(_check_identifier)
]
"""A lowercase slug of up to 32 characters, such as dana or reviewer-2: the ids of agents and
people. It starts with a letter and holds letters, digits and single hyphens."""

DisplayName = Annotated[
    str,
    StringConstraints(min_length=1, max_length=64),
    AfterValidator(_check_no_control_characters),
]
"""A name people read, such as Acme or Dana Ortiz: 1 to 64 characters, with no control
characters."""
