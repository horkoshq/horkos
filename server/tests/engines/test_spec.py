"""spec.py: what ToolSpec, TurnInput, SessionSpec and AppliedSettings accept."""

from pathlib import Path
from typing import Any

import pytest

from horkos.engines import AppliedSettings, SessionSpec, ToolSpec, TurnInput

SCHEMA: dict[str, Any] = {"type": "object", "properties": {"path": {"type": "string"}}}


def tool(**fields: Any) -> ToolSpec:
    values: dict[str, Any] = {
        "name": "read_file",
        "description": "Read one file of Acme's repository.",
        "input_schema": SCHEMA,
    }
    return ToolSpec(**(values | fields))


def spec(**fields: Any) -> SessionSpec:
    values: dict[str, Any] = {
        "agent_id": "reviewer",
        "instructions": "Review the change for Dana.",
        "model": "acme-large",
    }
    return SessionSpec(**(values | fields))


def test_a_tool_keeps_its_own_copy_of_the_schema() -> None:
    schema: dict[str, Any] = {"type": "object", "properties": {}}
    made = tool(input_schema=schema)
    schema["type"] = "array"
    assert made.input_schema["type"] == "object"


@pytest.mark.parametrize(
    ("fields", "problem", "message"),
    [
        ({"name": "read file"}, ValueError, "letters, digits, underscores or hyphens"),
        ({"name": "x" * 65}, ValueError, "1 to 64"),
        ({"name": ""}, ValueError, "tool name must not be empty"),
        ({"description": ""}, ValueError, "description of tool read_file must not be empty"),
        ({"input_schema": []}, TypeError, "must be a dict"),
        ({"input_schema": {"type": "array"}}, ValueError, '"type": "object"'),
        ({"input_schema": {"type": "object", "x": {1, 2}}}, ValueError, "set, which isn't plain"),
    ],
)
def test_a_bad_tool_is_refused(
    fields: dict[str, Any], problem: type[Exception], message: str
) -> None:
    with pytest.raises(problem, match=message):
        tool(**fields)


def test_turn_input_needs_text() -> None:
    assert TurnInput(text="Review U-7.").text == "Review U-7."
    with pytest.raises(ValueError, match="turn's text must not be empty"):
        TurnInput(text="  ")


def test_a_full_spec() -> None:
    made = spec(
        effort="high",
        tools=(tool(), tool(name="search")),
        working_folder=Path.cwd(),
        resume_from="session-1",
    )
    assert made.tool("search") is not None
    assert made.tool("write_file") is None
    assert made.working_folder == Path.cwd()


@pytest.mark.parametrize(
    ("fields", "problem", "message"),
    [
        ({"agent_id": "the reviewer"}, ValueError, "agent_id 'the reviewer' has whitespace"),
        ({"instructions": ""}, ValueError, "instructions must not be empty"),
        ({"model": ""}, ValueError, "model must not be empty"),
        ({"effort": ""}, ValueError, "effort must not be empty"),
        ({"resume_from": "a\tb"}, ValueError, "whitespace"),
        ({"tools": [tool()]}, TypeError, "tools must be a tuple"),
        ({"tools": ("read_file",)}, TypeError, "Each tool must be a ToolSpec"),
        ({"tools": (tool(), tool())}, ValueError, "Two tools are named read_file"),
        ({"working_folder": "/tmp/acme"}, TypeError, "working_folder must be a Path"),  # noqa: S108
        ({"working_folder": Path("acme")}, ValueError, "working_folder must be absolute"),
    ],
)
def test_a_bad_spec_is_refused(
    fields: dict[str, Any], problem: type[Exception], message: str
) -> None:
    with pytest.raises(problem, match=message):
        spec(**fields)


def test_applied_settings() -> None:
    assert AppliedSettings(model="acme-large", effort=None).effort is None
    with pytest.raises(ValueError, match="effort must not be empty"):
        AppliedSettings(model="acme-large", effort="")
