"""HorkosConfig: every section of horkos.yaml, and the rules that span sections."""

from collections import Counter
from typing import Annotated, Final, Self

from pydantic import AfterValidator, Field, Strict, model_validator
from pydantic.config import JsonDict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.model_choice import check_choices
from horkos.config.sections.agents import Agent, Agents
from horkos.config.sections.backups import BACKUPS_RULE_SCHEMA, BackupsSection
from horkos.config.sections.engine import ClaudeCodeEngine, Engine
from horkos.config.sections.files import FilesSection
from horkos.config.sections.logging import LoggingSection
from horkos.config.sections.messages import MessagesSection
from horkos.config.sections.models import ModelsSection
from horkos.config.sections.operator import OperatorSection
from horkos.config.sections.paths import PathsSection
from horkos.config.sections.project import ProjectSection
from horkos.config.sections.repos import Repos
from horkos.config.sections.rooms import RoomsSection
from horkos.config.sections.server import ServerSection
from horkos.config.sections.threads import ThreadsSection

CURRENT_VERSION: Final = 2
"""The version of horkos.yaml's format that this Horkos reads. It counts changes to the file's
format, not releases of Horkos. Raise it only with a migration that takes a file of the version
before to this one: see "Changing the config format" in CONTRIBUTING.md."""


def _check_version(value: int) -> int:
    if value != CURRENT_VERSION:
        raise PydanticCustomError(
            "version_not_current",
            "horkos.yaml is version {value}; this Horkos reads version {current}.",
            {"value": value, "current": CURRENT_VERSION},
        )
    return value


FormatVersion = Annotated[int, Strict(), AfterValidator(_check_version)]
"""A version of the file's format: a whole number, never true or 1.0, equal to CURRENT_VERSION."""

RESERVED_IDS = {
    "operator": "it means the person who gives the GO",
    "all": "it means every agent at once",
    "everyone": "it means every agent and the operator at once",
    "room": "it means the room itself",
}
"""Words no agent can take as its id, each with the reason the room keeps it."""


def _check_reserved(ids: list[str]) -> None:
    for index, agent_id in enumerate(ids):
        if agent_id in RESERVED_IDS:
            raise PydanticCustomError(
                "reserved_agent_id",
                "Agent id {id} is reserved: {reason}. Choose another id.",
                {
                    "id": agent_id,
                    "reason": RESERVED_IDS[agent_id],
                    "key_path": f"agents[{index}].id",
                },
            )


def _check_unique(ids: list[str]) -> None:
    for agent_id, count in Counter(ids).items():
        if count > 1:
            second = [index for index, each in enumerate(ids) if each == agent_id][1]
            raise PydanticCustomError(
                "duplicate_agent_id",
                "Agent id {id} is used by {count} agents. Give each agent its own id.",
                {"id": agent_id, "count": count, "key_path": f"agents[{second}].id"},
            )


def _check_one_coordinator(agents: tuple[Agent, ...]) -> None:
    coordinators = [(index, agent.id) for index, agent in enumerate(agents) if agent.coordinator]
    if len(coordinators) > 1:
        raise PydanticCustomError(
            "several_coordinators",
            "Only one agent can be the coordinator, but coordinator is true for {ids}. "
            "Keep it on one agent.",
            {
                "ids": ", ".join(agent_id for _, agent_id in coordinators),
                "key_path": f"agents[{coordinators[1][0]}].coordinator",
            },
        )


def _check_handle(handle: str, ids: list[str]) -> None:
    if handle in ids:
        raise PydanticCustomError(
            "handle_is_agent_id",
            "The operator's handle {handle} is also an agent id. "
            "Give the operator or the agent another one.",
            {"handle": handle, "key_path": "operator.handle"},
        )


def _check_message_prefix(messages: str, rooms: str) -> None:
    if messages == rooms:
        raise PydanticCustomError(
            "message_prefix_is_room_prefix",
            "messages.id_prefix and rooms.id_prefix are both {prefix}, so {prefix}-3 could name "
            "a room or a message. Give messages another prefix, such as M.",
            {"prefix": messages, "key_path": "messages.id_prefix"},
        )


def _check_file_prefix(files: str, rooms: str, messages: str) -> None:
    for section, other in (("rooms", rooms), ("messages", messages)):
        if files == other:
            raise PydanticCustomError(
                "file_prefix_not_unique",
                "files.id_prefix and {section}.id_prefix are both {prefix}, so {prefix}-3 could "
                "name a file or something else. Give files another prefix, such as F.",
                {"section": section, "prefix": files, "key_path": "files.id_prefix"},
            )


AGENT_RULES_SCHEMA: JsonDict = {
    # _check_reserved: no agent's id is a reserved word.
    "allOf": [{"items": {"properties": {"id": {"not": {"enum": list(RESERVED_IDS)}}}}}],
    # _check_one_coordinator: at most one agent has coordinator: true.
    "contains": {"properties": {"coordinator": {"const": True}}, "required": ["coordinator"]},
    "minContains": 0,
    "maxContains": 1,
}
"""The rules above that JSON Schema can say, for the agents field. _check_unique and
_check_handle compare values with each other, which it can't: see CANT_EXPRESS in
horkos.config.schema."""


class HorkosConfig(ConfigModel):
    """The whole of horkos.yaml: the project, its operator, its repositories, its agents and how
    they run."""

    version: FormatVersion = Field(
        examples=[CURRENT_VERSION], json_schema_extra={"const": CURRENT_VERSION}
    )
    """The version of this file's format, not of Horkos. When an editor flags it, run horkos
    config migrate to update the file to the format this Horkos reads."""

    project: ProjectSection
    """The project this room works on."""

    operator: OperatorSection
    """The one person who gives the GO."""

    repos: Repos
    """Every repository the room works in: what each is called, where your clone is, where
    finished work is pushed, and how strictly its work is reviewed. The first is the default
    repo: work with no other evidence of its repo goes there."""

    paths: PathsSection = Field(default_factory=PathsSection)
    """Where Horkos keeps its own files."""

    server: ServerSection = Field(default_factory=ServerSection)
    """Where the room server listens."""

    logging: LoggingSection = Field(default_factory=LoggingSection)
    """How much Horkos logs, and how long it keeps the log files."""

    backups: BackupsSection = Field(
        default_factory=BackupsSection, json_schema_extra=BACKUPS_RULE_SCHEMA
    )
    """Where horkos backup writes, the age keys it encrypts to by default, and the schedule of
    automatic backups."""

    rooms: RoomsSection = Field(default_factory=RoomsSection)
    """How rooms are named, how long their titles and reasons may be, how many can be active at
    once, whether the first one opens by itself, and which changes need a reason."""

    threads: ThreadsSection = Field(default_factory=ThreadsSection)
    """The conversations inside a room: the title of every room's main thread, how long titles,
    ids and reasons may be, how many threads can be open, which tags they may carry, and which
    changes need a reason."""

    messages: MessagesSection = Field(default_factory=MessagesSection)
    """The posts in a thread: how their ids are shown, how long one may be, and how many files one
    may attach."""

    files: FilesSection = Field(default_factory=FilesSection)
    """The files people attach: the largest one kept, which kinds are kept, the longest name,
    what one room may hold, and how file ids are shown."""

    agents: Agents = Field(json_schema_extra=AGENT_RULES_SCHEMA)
    """The agents in the room, each with the role file it follows."""

    engine: Engine = Field(default_factory=ClaudeCodeEngine)
    """What runs the agents' sessions. It defaults to claude-code."""

    models: ModelsSection = Field(default_factory=ModelsSection)
    """The model and effort level each agent runs at: a default, presets, and a choice for a
    role. An agent can override them too."""

    @model_validator(mode="after")
    def _check_rules_across_sections(self) -> Self:
        """Check the rules that span sections, and stop at the first one broken.

        Each error's ctx holds key_path, the key at fault, such as agents[2].id, so the loader
        can point at its line. A new rule here must add it too.
        """
        ids = [agent.id for agent in self.agents]
        _check_reserved(ids)
        _check_unique(ids)
        _check_one_coordinator(self.agents)
        _check_handle(self.operator.handle, ids)
        _check_message_prefix(self.messages.id_prefix, self.rooms.id_prefix)
        _check_file_prefix(self.files.id_prefix, self.rooms.id_prefix, self.messages.id_prefix)
        check_choices(self)
        return self
