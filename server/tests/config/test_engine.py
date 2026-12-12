from typing import Any

import pytest
from pydantic import TypeAdapter

from horkos.config import (
    CAPABILITIES,
    ClaudeCodeEngine,
    Engine,
    FakeEngine,
    ManagedAgentsEngine,
    engine_facts,
)
from tests.config.examples import errors

ENGINE: TypeAdapter[Any] = TypeAdapter(Engine)


def test_claude_code_signs_in_with_a_subscription_on_the_host_by_default() -> None:
    assert ENGINE.validate_python({"kind": "claude-code"}) == ClaudeCodeEngine(
        auth="subscription", runtime="host"
    )


def test_kind_defaults_to_claude_code() -> None:
    assert ENGINE.validate_python({}) == ClaudeCodeEngine()
    assert ENGINE.validate_python({"runtime": "docker"}) == ClaudeCodeEngine(runtime="docker")


@pytest.mark.parametrize(
    ("data", "engine"),
    [
        ({"kind": "fake"}, FakeEngine()),
        ({"kind": "managed-agents"}, ManagedAgentsEngine()),
        ({"kind": "claude-code", "auth": "api-key"}, ClaudeCodeEngine(auth="api-key")),
    ],
)
def test_kind_picks_the_engine(data: dict[str, str], engine: object) -> None:
    assert ENGINE.validate_python(data) == engine


def test_an_engine_model_passes_through() -> None:
    assert ENGINE.validate_python(FakeEngine()) == FakeEngine()


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"kind": "fake", "auth": "api-key"}, "auth"),
        ({"kind": "managed-agents", "runtime": "docker"}, "runtime"),
    ],
)
def test_a_setting_of_another_kind_names_its_kind(data: dict[str, str], field: str) -> None:
    kind = data["kind"]
    assert errors(ENGINE, data) == [
        (
            "",
            f"{field} is a setting of the claude-code engine, not {kind}. "
            f"Set kind: claude-code, or remove {field}.",
        )
    ]


def test_an_unknown_setting_is_refused() -> None:
    assert errors(ENGINE, {"kind": "fake", "speed": 2}) == [
        ("fake.speed", "Extra inputs are not permitted")
    ]


@pytest.mark.parametrize("kind", ["codex", 3, ["fake"]])
def test_an_unknown_kind_is_refused(kind: object) -> None:
    assert errors(ENGINE, {"kind": kind}) == [
        (
            "",
            f"Input tag '{kind}' found using 'kind' does not match any of the expected tags: "
            "'fake', 'claude-code', 'managed-agents'",
        )
    ]


@pytest.mark.parametrize(
    ("field", "value", "allowed"),
    [("auth", "token", "'subscription' or 'api-key'"), ("runtime", "vm", "'host' or 'docker'")],
)
def test_claude_code_settings_take_one_of_their_values(
    field: str, value: str, allowed: str
) -> None:
    assert errors(ENGINE, {field: value}) == [
        (f"claude-code.{field}", f"Input should be {allowed}")
    ]


def test_an_engine_is_a_mapping() -> None:
    assert errors(ENGINE, "fake") == [
        ("", "Input should be a valid dictionary or object to extract fields from")
    ]


def test_the_fake_engine_runs_at_natural_speed_with_no_script_or_cap_by_default() -> None:
    assert ENGINE.validate_python({"kind": "fake"}) == FakeEngine(
        script=None, time_scale=1.0, effort_cap=None
    )


def test_the_fake_engine_takes_a_script_a_time_scale_and_an_effort_cap() -> None:
    data = {"kind": "fake", "script": "demo/fake.yml", "time_scale": 0, "effort_cap": "medium"}
    engine = ENGINE.validate_python(data)
    assert engine == FakeEngine(script="demo/fake.yml", time_scale=0.0, effort_cap="medium")


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        (
            "script",
            "fake.json",
            "fake.json isn't a YAML file. A fake engine script's name ends in .yaml or .yml.",
        ),
        (
            "script",
            "../fake.yaml",
            "../fake.yaml goes up a folder. Keep the file inside the "
            "folder that holds horkos.yaml, with no .. in its path.",
        ),
        ("time_scale", -1, "Input should be greater than or equal to 0"),
        ("time_scale", "1", "Input should be a valid number"),
        ("time_scale", float("inf"), "Input should be a finite number"),
        ("effort_cap", "max", "Input should be 'low', 'medium' or 'high'"),
    ],
)
def test_the_fake_engines_settings_are_checked(field: str, value: object, message: str) -> None:
    assert errors(ENGINE, {"kind": "fake", field: value}) == [(f"fake.{field}", message)]


def test_the_effort_cap_takes_the_fake_engines_efforts() -> None:
    allowed = FakeEngine.model_json_schema()["properties"]["effort_cap"]["anyOf"][0]["enum"]
    assert tuple(allowed) == tuple(engine_facts(CAPABILITIES, "fake").efforts)
