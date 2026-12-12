"""The agents section: the agents in the room, each with the role file it follows."""

import re
from typing import Annotated, Any

from pydantic import AfterValidator, Field, StrictBool, StringConstraints
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.types import DisplayName, EffortLevel, Identifier, ModelName, PresetName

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


def _check_markdown(value: str) -> str:
    if not value.endswith(".md"):
        raise PydanticCustomError(
            "role_not_markdown",
            "{path} isn't a Markdown file. A role file's name ends in .md.",
            {"path": value},
        )
    return value


RoleFile = Annotated[
    RelativeFile,
    AfterValidator(_check_markdown),
    Field(json_schema_extra={"pattern": r"\.md$", "patternErrorMessage": "End the name in .md."}),
]
"""A RelativeFile that ends in .md."""


def _id_as_name(data: dict[str, Any]) -> str:
    return data["id"]


class Agent(ConfigModel):
    """One agent in the room: its id, its name, the role file it follows, and, when it differs
    from its role's, its model and effort."""

    id: Identifier = Field(examples=["reviewer"])
    """The agent's id, such as reviewer. Keep it for the agent's whole life: another id means
    another agent."""

    name: DisplayName = Field(default_factory=_id_as_name, examples=["Reviewer"])
    """The agent's name, as the room shows it. It defaults to the id."""

    role: RoleFile = Field(examples=["roles/reviewer.md"])
    """The agent's role file: Markdown that tells it what it does. Write the path from the
    folder that holds horkos.yaml."""

    coordinator: StrictBool = Field(default=False, examples=[True])
    """Whether this agent coordinates the others. At most one agent can."""

    preset: PresetName | None = Field(default=None, examples=["fast"])
    """A preset for this agent alone, such as fast. Its model and effort override the role's and
    the default's."""

    model: ModelName | None = Field(default=None, examples=["opus"])
    """The model for this agent alone, such as opus. It overrides the role's, the default's and
    this agent's preset's."""

    effort: EffortLevel | None = Field(default=None, examples=["high"])
    """The effort level for this agent alone, such as high. It overrides the role's, the
    default's and this agent's preset's, and keeps the model they chose."""


def _check_not_empty(agents: tuple[Agent, ...]) -> tuple[Agent, ...]:
    if not agents:
        raise PydanticCustomError("no_agents", "Add at least one agent under agents.")
    return agents


Agents = Annotated[
    tuple[Agent, ...],
    AfterValidator(_check_not_empty),
    Field(json_schema_extra={"minItems": 1}),
]
"""The agents in the room: at least one, each with its own id."""
