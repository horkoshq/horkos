import pytest
from pydantic import ValidationError

from horkos.config import (
    Agent,
    ClaudeCodeEngine,
    FakeEngine,
    HorkosConfig,
    OperatorSection,
    PathsSection,
    ProjectSection,
    RepoEntry,
    ServerSection,
)
from tests.config.examples import Data, errors, fake_engine, full, minimal


def with_agents(*agents: dict[str, object]) -> Data:
    config = minimal()
    config["agents"] = list(agents)
    return config


def agent(agent_id: str, *, coordinator: bool = False) -> dict[str, object]:
    return {"id": agent_id, "role": f"roles/{agent_id}.md", "coordinator": coordinator}


def test_the_minimal_config_fills_in_every_default() -> None:
    config = HorkosConfig.model_validate(minimal())
    assert config == HorkosConfig(
        version=2,
        project=ProjectSection(name="Acme"),
        operator=OperatorSection(name="Dana Ortiz", handle="dana"),
        repos=(
            RepoEntry(
                id="acme",
                path="~/code/acme",
                github=None,
                remote="origin",
                push_branch=None,
                review="by-hash",
            ),
        ),
        paths=PathsSection(state=None),
        server=ServerSection(host="127.0.0.1", port=8787),
        agents=(Agent(id="reviewer", name="reviewer", role="roles/reviewer.md"),),
        engine=ClaudeCodeEngine(auth="subscription", runtime="host"),
    )


def test_the_full_config_keeps_every_value() -> None:
    assert HorkosConfig.model_validate(full()).model_dump(mode="json") == full()


def test_the_fake_engine_config_keeps_every_value() -> None:
    dumped = HorkosConfig.model_validate(fake_engine()).model_dump(mode="json")
    assert dumped["engine"] == fake_engine()["engine"]


def test_the_engine_section_takes_any_kind() -> None:
    config = minimal() | {"engine": {"kind": "fake"}}
    assert HorkosConfig.model_validate(config).engine == FakeEngine()


def test_an_empty_file_lists_the_required_sections() -> None:
    assert errors(HorkosConfig, {}) == [
        ("version", "Field required"),
        ("project", "Field required"),
        ("operator", "Field required"),
        ("repos", "Field required"),
        ("agents", "Field required"),
    ]


@pytest.mark.parametrize(
    ("agent_id", "reason"),
    [
        ("operator", "it means the person who gives the GO"),
        ("all", "it means every agent at once"),
        ("everyone", "it means every agent and the operator at once"),
        ("room", "it means the room itself"),
    ],
)
def test_a_reserved_word_is_not_an_agent_id(agent_id: str, reason: str) -> None:
    assert errors(HorkosConfig, with_agents(agent(agent_id))) == [
        ("", f"Agent id {agent_id} is reserved: {reason}. Choose another id.")
    ]


def test_agent_ids_are_unique() -> None:
    config = with_agents(agent("reviewer"), agent("builder"), agent("reviewer"), agent("reviewer"))
    assert errors(HorkosConfig, config) == [
        ("", "Agent id reviewer is used by 3 agents. Give each agent its own id.")
    ]


def test_one_coordinator_is_allowed() -> None:
    config = with_agents(agent("lead", coordinator=True), agent("reviewer"))
    assert [a.coordinator for a in HorkosConfig.model_validate(config).agents] == [True, False]


def test_at_most_one_agent_is_the_coordinator() -> None:
    config = with_agents(
        agent("lead", coordinator=True), agent("reviewer"), agent("builder", coordinator=True)
    )
    assert errors(HorkosConfig, config) == [
        (
            "",
            "Only one agent can be the coordinator, but coordinator is true for lead, builder. "
            "Keep it on one agent.",
        )
    ]


def test_the_operator_handle_is_not_an_agent_id() -> None:
    config = with_agents(agent("reviewer"), agent("dana"))
    assert errors(HorkosConfig, config) == [
        (
            "",
            "The operator's handle dana is also an agent id. "
            "Give the operator or the agent another one.",
        )
    ]


def test_the_rules_run_only_once_every_section_is_valid() -> None:
    config = with_agents(agent("all"), agent("all"))
    config["server"] = {"port": -1}
    assert errors(HorkosConfig, config) == [
        ("server.port", "Input should be greater than or equal to 0")
    ]


@pytest.mark.parametrize(
    ("agents", "operator_handle", "key_path"),
    [
        ((agent("lead"), agent("room")), "dana", "agents[1].id"),
        ((agent("lead"), agent("b"), agent("lead"), agent("lead")), "dana", "agents[2].id"),
        (
            (agent("a", coordinator=True), agent("b"), agent("c", coordinator=True)),
            "dana",
            "agents[2].coordinator",
        ),
        ((agent("lead"),), "lead", "operator.handle"),
    ],
)
def test_each_rule_names_the_key_at_fault(
    agents: tuple[dict[str, object], ...], operator_handle: str, key_path: str
) -> None:
    # The loader reads key_path to point at the line, so every rule here must set it.
    config = with_agents(*agents)
    config["operator"]["handle"] = operator_handle
    with pytest.raises(ValidationError) as caught:
        HorkosConfig.model_validate(config)
    [error] = caught.value.errors()
    assert error.get("ctx", {}).get("key_path") == key_path
