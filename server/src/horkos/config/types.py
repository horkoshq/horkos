"""Field types that more than one section of horkos.yaml uses.

A type moves here when a second section needs it. Until then, it stays in its section's file.
Each type that checks a rule in code also carries the rule's JSON Schema form, beside it, so
editors check what the loader checks. patternErrorMessage is what an editor shows when the
pattern fails, and the reference prints it as the rule in words.
"""

import re
import unicodedata
from typing import Annotated

from pydantic import AfterValidator, Field, Strict, StringConstraints
from pydantic.config import JsonDict, JsonValue
from pydantic_core import PydanticCustomError

from horkos.config.model_choice.capabilities import CAPABILITIES
from horkos.config.model_choice.table import known_model_names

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
    str,
    StringConstraints(min_length=1, max_length=32),
    AfterValidator(_check_identifier),
    Field(
        json_schema_extra={
            "pattern": f"^{IDENTIFIER_SHAPE.pattern}$",
            "patternErrorMessage": "Use lowercase letters, digits and single hyphens, "
            "starting with a letter.",
        }
    ),
]
"""A lowercase slug of up to 32 characters, such as dana or reviewer-2: the ids of agents and
people. It starts with a letter and holds letters, digits and single hyphens."""

DisplayName = Annotated[
    str,
    StringConstraints(min_length=1, max_length=64),
    AfterValidator(_check_no_control_characters),
    Field(
        json_schema_extra={
            # Unicode's control characters, category Cc: U+0000 to U+001F and U+007F to U+009F.
            "pattern": r"^[^\u0000-\u001F\u007F-\u009F]*$",
            "patternErrorMessage": "No control characters, such as tabs or line breaks.",
        }
    ),
]
"""A name people read, such as Acme or Dana Ortiz: 1 to 64 characters, with no control
characters."""


PresetName = Identifier
"""A preset's name, such as fast or careful: a built-in preset's, or one under models.presets."""


def _check_model_name(value: str) -> str:
    if any(character.isspace() for character in value):
        raise PydanticCustomError(
            "model_name",
            "{value} isn't a model name: a model's name has no spaces in it. "
            "Write it as the engine does, such as opus.",
            {"value": value},
        )
    return value


def _suggest_known_models(schema: JsonDict) -> None:
    """Editors suggest every model the capability table knows, and still take any other name,
    for a model newer than this Horkos that models.extra_models adds."""
    plain: JsonDict = {key: schema.pop(key) for key in ("type", "minLength", "maxLength")}
    plain |= {"pattern": r"^\S+$", "patternErrorMessage": "No spaces."}
    known: list[JsonValue] = [*known_model_names(CAPABILITIES)]
    schema["anyOf"] = [{"enum": known}, plain]


ModelName = Annotated[
    str,
    StringConstraints(min_length=1, max_length=100),
    AfterValidator(_check_model_name),
    Field(json_schema_extra=_suggest_known_models),
]
"""A model's name, as the configured engine takes it: an alias such as opus, or a full id. 1 to
100 characters, with no spaces. Which names are valid depends on the engine."""

EFFORT_SHAPE = re.compile(r"[a-z]+")


def _check_effort_word(value: str) -> str:
    if EFFORT_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "effort_word",
            "{value} isn't an effort level: write it as one lowercase word, such as high.",
            {"value": value},
        )
    return value


EffortLevel = Annotated[
    str,
    StringConstraints(min_length=1, max_length=16),
    AfterValidator(_check_effort_word),
    Field(
        json_schema_extra={
            "pattern": f"^{EFFORT_SHAPE.pattern}$",
            "patternErrorMessage": "One lowercase word, such as high.",
        }
    ),
]
"""An effort level, such as high: one lowercase word. Which levels are valid, if any, depends on
the engine and the model."""

LocalPath = Annotated[str, StringConstraints(min_length=1)]
"""A path on this machine, which may start with ~ for your home folder. Only its shape is checked
here: the code that opens it resolves it, with resolve_local_path."""

DRIVE_LETTER = re.compile(r"[A-Za-z]:")


def _check_relative_file(value: str) -> str:
    if "\\" in value:
        raise PydanticCustomError(
            "path_backslash",
            "{path} uses backslashes. Use forward slashes, such as roles/reviewer.md, "
            "so the config works on every system.",
            {"path": value},
        )
    if value.startswith(("/", "~")) or DRIVE_LETTER.match(value):
        raise PydanticCustomError(
            "path_not_relative",
            "{path} isn't relative. Write it from the folder that holds horkos.yaml, "
            "such as roles/reviewer.md.",
            {"path": value},
        )
    if ".." in value.split("/"):
        raise PydanticCustomError(
            "path_parent",
            "{path} goes up a folder. Keep the file inside the folder that holds horkos.yaml, "
            "with no .. in its path.",
            {"path": value},
        )
    return value


RelativeFile = Annotated[
    str,
    StringConstraints(min_length=1),
    AfterValidator(_check_relative_file),
    Field(
        json_schema_extra={
            # One pattern for each check above, in the same order, so each fails on its own.
            "allOf": [
                {
                    "pattern": r"^[^\\]*$",
                    "patternErrorMessage": "Use forward slashes, not backslashes.",
                },
                {
                    "pattern": r"^(?![/~]|[A-Za-z]:)",
                    "patternErrorMessage": "Write it from the folder that holds horkos.yaml: "
                    "no leading /, ~ or drive letter.",
                },
                {
                    "pattern": r"^(?!(?:[\s\S]*/)?\.\.(?:/|$))",
                    "patternErrorMessage": "Keep it inside the folder that holds horkos.yaml: "
                    "no .. in the path.",
                },
            ]
        }
    ),
]
"""A file inside the folder that holds horkos.yaml, such as roles/reviewer.md. It uses forward
slashes and no .., and starts with no /, ~ or drive letter, so it means the same on every
system."""

DURATION_SHAPE = re.compile(
    r"(?:[1-9]|[12][0-9]|30)d|(?:[1-9][0-9]?|[1-6][0-9]{2}|7[01][0-9]|720)h"
)
"""A whole number of hours or days from 1h to 30d: 1 to 720 with h, or 1 to 30 with d."""


def _check_duration(value: str) -> str:
    if DURATION_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "duration",
            "{value} isn't a duration Horkos takes. Write a whole number of hours or days from "
            "1h to 30d, such as 6h, 1d or 7d.",
            {"value": value},
        )
    return value


Duration = Annotated[
    str,
    AfterValidator(_check_duration),
    Field(
        json_schema_extra={
            "pattern": f"^(?:{DURATION_SHAPE.pattern})$",
            "patternErrorMessage": "A whole number of hours or days from 1h to 30d, such as 6h, "
            "1d or 7d.",
        }
    ),
]
"""How long between two things, such as 6h, 1d or 7d: a whole number of hours (h) or days (d),
from 1 hour to 30 days. horkos.backups.automatic.schedule reads it as a timedelta."""


TITLE_MOST = 200
"""The highest limit on a title, in characters, for rooms and threads alike."""
TitleChars = Annotated[int, Strict(), Field(ge=10, le=TITLE_MOST)]
"""The longest title, in characters: rooms.title_max_chars and threads.title_max_chars."""
ReasonChars = Annotated[int, Strict(), Field(ge=20, le=2000)]
"""The longest reason for a change, in characters: rooms and threads."""
