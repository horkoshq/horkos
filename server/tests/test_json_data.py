"""json_data.py: json_problem() accepts plain JSON data only, and names what's wrong."""

import pytest

from horkos.json_data import MAX_DEPTH, json_problem


@pytest.mark.parametrize("value", [None, "a", 1, 1.5, True, [1, [2]], {"a": {"b": [None]}}])
def test_plain_data_has_no_problem(value: object) -> None:
    assert json_problem(value) is None


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        (float("nan"), "The value holds nan, which JSON can't represent."),
        ([1, float("inf")], "The value holds inf, which JSON can't represent."),
        ({1: "a"}, "The value has a key that isn't a string: 1."),
        ({"a": {"b": (1,)}}, "The value holds a tuple, which isn't plain JSON data."),
        (b"x", "The value holds a bytes, which isn't plain JSON data."),
    ],
)
def test_each_problem_is_named(value: object, problem: str) -> None:
    assert json_problem(value) == problem


def test_too_deep() -> None:
    value: object = "leaf"
    for _ in range(MAX_DEPTH + 1):
        value = [value]
    assert (
        json_problem(value, "payload")
        == f"The payload is nested more than {MAX_DEPTH} levels deep."
    )
