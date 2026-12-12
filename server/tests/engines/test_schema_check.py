"""contract/schema_check.py: the keywords the tool-call rule checks arguments against."""

from typing import Any

import pytest

from horkos.engines.contract.schema_check import schema_problems

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "query": {"type": "string"},
        "limit": {"type": ["integer", "null"]},
        "mode": {"enum": ["fast", "full"]},
        "version": {"const": 1},
        "tags": {"type": "array", "items": {"type": "string"}},
        "ratio": {"type": "number"},
    },
    "required": ["query"],
    "additionalProperties": False,
}


def test_valid_arguments() -> None:
    arguments = {"query": "acme", "limit": None, "mode": "fast", "version": 1, "tags": ["a"]}
    assert schema_problems(arguments | {"ratio": 0.5}, SCHEMA) == []


@pytest.mark.parametrize(
    ("arguments", "problem"),
    [
        ({}, "query is required, and missing."),
        ({"query": 7}, "query should be string, got 7."),
        ({"query": "a", "limit": True}, "limit should be integer or null, got True."),
        ({"query": "a", "mode": "slow"}, "mode should be one of ['fast', 'full'], got 'slow'."),
        ({"query": "a", "version": 2}, "version should be 1, got 2."),
        ({"query": "a", "tags": ["x", 3]}, "tags[1] should be string, got 3."),
        ({"query": "a", "extra": 1}, "extra isn't a property the schema allows."),
    ],
)
def test_each_problem_is_named(arguments: dict[str, Any], problem: str) -> None:
    assert schema_problems(arguments, SCHEMA) == [problem]


def test_a_value_of_the_wrong_type_at_the_top() -> None:
    assert schema_problems([], {"type": "object"}) == ["the arguments should be object, got []."]


def test_additional_properties_as_a_schema() -> None:
    schema: dict[str, Any] = {"type": "object", "additionalProperties": {"type": "integer"}}
    assert schema_problems({"a": 1, "b": "2"}, schema) == ["b should be integer, got '2'."]
