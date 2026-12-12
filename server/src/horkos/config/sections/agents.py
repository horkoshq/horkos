"""The agents section: the agents in the room, each with the role file it follows."""

from typing import Annotated, Any

from pydantic import AfterValidator, Field, StrictBool
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.types import (
    DisplayName,
    EffortLevel,
    Identifier,
    ModelName,
    PresetName,
    RelativeFile,
)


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
