"""What an engine is told: SessionSpec to start a session, TurnInput for each turn, ToolSpec for
each tool, and AppliedSettings, what the engine says it really used.

These are plain values: no config objects, no secrets, nothing read from disk. The room builds
them from horkos.yaml and the role files (P1.8-3, P1.11-6); an engine only reads them. That keeps
every engine independent of the config format, and testable with values written by hand.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from horkos.engines.values import (
    NAME,
    check_name,
    check_optional_name,
    check_text,
    check_type,
    frozen_object,
)
from horkos.json_data import JsonData


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolSpec:
    """A tool the agent may call: its name, what it's for, and the JSON Schema of its input.

    The engine shows all three to the model. When the model calls the tool, the engine passes the
    call to the turn's ToolHandler: the engine never runs a tool itself.
    """

    name: str
    """1 to 64 letters, digits, underscores and hyphens, such as read_file. Unique in a spec."""
    description: str
    """What the tool does and when to use it, written for the model."""
    input_schema: Mapping[str, JsonData]
    """The JSON Schema of the tool's arguments. Always an object schema: `"type": "object"`."""

    def __post_init__(self) -> None:
        check_text("The tool name", self.name)
        if not NAME.fullmatch(self.name):
            raise ValueError(
                f"The tool name {self.name!r} must be 1 to 64 letters, digits, underscores "
                "or hyphens."
            )
        check_text(f"The description of tool {self.name}", self.description)
        schema = frozen_object(f"input schema of tool {self.name}", self.input_schema)
        if schema.get("type") != "object":
            raise ValueError(
                f'The input schema of tool {self.name} must have "type": "object", since a '
                "tool's arguments are always a JSON object."
            )
        object.__setattr__(self, "input_schema", schema)


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnInput:
    """What the operator or the room says to the agent in one turn.

    Text only for now. It's a dataclass, not a str, so attachments (P1.3-2) can be added as new
    fields with defaults, without changing any engine that reads only `text`.
    """

    text: str
    """The message, as the agent will read it."""

    def __post_init__(self) -> None:
        check_text("The turn's text", self.text)


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionSpec:
    """Everything an engine needs to start one agent's session, as plain values.

    It holds no secrets: credentials reach an engine through its constructor. It's checked when
    made, so an engine can trust every field.
    """

    agent_id: str
    """The agent this session runs, such as reviewer. For logs and the engine's own records."""
    instructions: str
    """The system text: the agent's role file and the room's rules, assembled by P1.8-3."""
    model: str
    """The model to run, as the engine names it."""
    effort: str | None = None
    """The effort level to run at, such as high, or None to leave it to the engine. An engine
    with no effort levels refuses a spec that sets one."""
    tools: tuple[ToolSpec, ...] = ()
    """The tools the agent may call, each with a unique name."""
    working_folder: Path | None = None
    """The folder the agent works in, as an absolute path, or None when it has none."""
    resume_from: str | None = None
    """The id of an earlier session to continue, or None to start afresh. Only on an engine
    whose info says it can resume."""
    _tools_by_name: Mapping[str, ToolSpec] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        check_name("agent_id", self.agent_id)
        check_text("instructions", self.instructions)
        check_name("model", self.model)
        check_optional_name("effort", self.effort)
        check_optional_name("resume_from", self.resume_from)
        check_type("tools", self.tools, tuple)
        by_name: dict[str, ToolSpec] = {}
        for tool in self.tools:
            check_type("Each tool", tool, ToolSpec)
            if tool.name in by_name:
                raise ValueError(f"Two tools are named {tool.name}: each name must be unique.")
            by_name[tool.name] = tool
        object.__setattr__(self, "_tools_by_name", by_name)
        if self.working_folder is not None:
            check_type("working_folder", self.working_folder, Path)
            if not self.working_folder.is_absolute():
                raise ValueError(f"working_folder must be absolute, got {self.working_folder}.")

    def tool(self, name: str) -> ToolSpec | None:
        """The tool named `name`, or None when the spec has no such tool."""
        return self._tools_by_name.get(name)


@dataclass(frozen=True, slots=True, kw_only=True)
class AppliedSettings:
    """The model and effort a session really runs at, which the engine reports after start.

    They can differ from the spec's: an engine may lower an effort its model or plan caps. When
    they do, the session's first turn begins with a Notice saying so, and the room shows it as
    "capped to medium" (P1.11-6).
    """

    model: str
    """The model the session runs."""
    effort: str | None
    """The effort it runs at, or None when the engine uses its own default or has no levels."""

    def __post_init__(self) -> None:
        check_name("model", self.model)
        check_optional_name("effort", self.effort)
