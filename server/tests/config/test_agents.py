from typing import Any

import pytest
from pydantic import TypeAdapter

from horkos.config import Agent, Agents
from tests.config.examples import errors

AGENTS: TypeAdapter[Any] = TypeAdapter(Agents)


def agent(**fields: object) -> dict[str, object]:
    return {"id": "reviewer", "role": "roles/reviewer.md", **fields}


def role_errors(role: str) -> list[tuple[str, str]]:
    return errors(Agent, agent(role=role))


def test_an_agent_needs_an_id_and_a_role() -> None:
    # The name defaults to the id, so Pydantic adds a note on name when the id is missing.
    assert errors(Agent, {}) == [
        ("id", "Field required"),
        (
            "name",
            "The default factory uses validated data, but at least one validation error occurred",
        ),
        ("role", "Field required"),
    ]


def test_the_name_defaults_to_the_id() -> None:
    assert Agent.model_validate(agent()).name == "reviewer"
    assert Agent.model_validate(agent(name="Reviewer")).name == "Reviewer"


def test_an_agent_is_not_the_coordinator_by_default() -> None:
    assert Agent.model_validate(agent()).coordinator is False
    assert Agent.model_validate(agent(coordinator=True)).coordinator is True


@pytest.mark.parametrize("value", ["yes", "true", 1])
def test_coordinator_is_a_bool_as_written(value: object) -> None:
    assert errors(Agent, agent(coordinator=value)) == [
        ("coordinator", "Input should be a valid boolean")
    ]


@pytest.mark.parametrize(
    "role", ["reviewer.md", "roles/reviewer.md", "roles/team/lead.md", "roles/a..b.md", "./a.md"]
)
def test_a_role_is_a_markdown_file_inside_the_config_folder(role: str) -> None:
    assert Agent.model_validate(agent(role=role)).role == role


@pytest.mark.parametrize("role", ["roles\\reviewer.md", "roles/team\\lead.md"])
def test_a_role_refuses_backslashes(role: str) -> None:
    assert role_errors(role) == [
        (
            "role",
            f"{role} uses backslashes. Use forward slashes, such as roles/reviewer.md, "
            "so the config works on every system.",
        )
    ]


@pytest.mark.parametrize(
    "role", ["/roles/reviewer.md", "//server/roles/a.md", "~/roles/a.md", "C:/roles/a.md", "c:a.md"]
)
def test_a_role_refuses_an_absolute_path(role: str) -> None:
    assert role_errors(role) == [
        (
            "role",
            f"{role} isn't relative. Write it from the folder that holds horkos.yaml, "
            "such as roles/reviewer.md.",
        )
    ]


@pytest.mark.parametrize("role", ["../reviewer.md", "roles/../../reviewer.md", "roles/../a.md"])
def test_a_role_refuses_parent_folders(role: str) -> None:
    assert role_errors(role) == [
        (
            "role",
            f"{role} goes up a folder. Keep the file inside the folder that holds horkos.yaml, "
            "with no .. in its path.",
        )
    ]


@pytest.mark.parametrize("role", ["roles/reviewer.txt", "roles/reviewer", "roles/", "roles/a.MD"])
def test_a_role_is_a_markdown_file(role: str) -> None:
    assert role_errors(role) == [
        ("role", f"{role} isn't a Markdown file. A role file's name ends in .md.")
    ]


def test_a_role_is_not_empty() -> None:
    assert role_errors(" ") == [("role", "String should have at least 1 character")]


def test_the_agents_are_a_list_of_at_least_one() -> None:
    agents = AGENTS.validate_python([agent(), agent(id="builder", role="roles/builder.md")])
    assert [each.id for each in agents] == ["reviewer", "builder"]
    assert errors(AGENTS, []) == [("", "Add at least one agent under agents.")]
    assert AGENTS.json_schema()["minItems"] == 1
