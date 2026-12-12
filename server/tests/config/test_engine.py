from typing import Any

import pytest
from pydantic import TypeAdapter

from horkos.config import ClaudeCodeEngine, Engine, FakeEngine, ManagedAgentsEngine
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
