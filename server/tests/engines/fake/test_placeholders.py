import re

import pytest

from horkos.engines.fake import PLACEHOLDERS
from horkos.engines.fake.placeholders import (
    PlaceholderValues,
    check_json_placeholders,
    check_placeholders,
    fill,
    fill_json,
)

VALUES = PlaceholderValues(agent="reviewer", input="Check the merge.", turn=3, last_result="ok")


def test_the_names_are_the_four_documented() -> None:
    assert PLACEHOLDERS == ("agent", "input", "turn", "last_result")


@pytest.mark.parametrize(
    ("text", "filled"),
    [
        (
            "{agent} on turn {turn}: {input} -> {last_result}",
            "reviewer on turn 3: Check the merge. -> ok",
        ),
        ("{input:.5}", "Check"),
        ("{turn:03}", "003"),
        ("{{agent}} is literal", "{agent} is literal"),
        ("no placeholders", "no placeholders"),
    ],
)
def test_fill_replaces_each_placeholder(text: str, filled: str) -> None:
    check_placeholders(text)
    assert fill(text, VALUES) == filled


def test_last_result_is_empty_before_any_call() -> None:
    values = PlaceholderValues(agent="reviewer", input="x", turn=1)
    assert fill("[{last_result}]", values) == "[]"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            "{nope}",
            "{nope} isn't a placeholder: use {agent}, {input}, {turn} or {last_result}, "
            "or write {{ and }} for braces.",
        ),
        ("{}", "{} isn't a placeholder"),
        ("{input.upper}", "{input.upper} isn't a placeholder"),
        ("{agent[0]}", "{agent[0]} isn't a placeholder"),
        ("a } b", "'a } b' has a lone { or }: write {{ or }} for a brace itself."),
        ("a { b", "'a { b' has a lone { or }"),
        ("{turn:.80}", "'{turn:.80}' can't be filled in: Precision not allowed in integer format"),
        ("{input:{nope}}", "'{input:{nope}}' can't be filled in: 'nope'."),
    ],
)
def test_an_unknown_or_unfillable_placeholder_is_refused(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)) as raised:
        check_placeholders(text)
    assert str(raised.value).startswith(message)


def test_json_placeholders_fill_every_string_but_keys() -> None:
    value = {"{agent}": ["{input:.5}", 2, {"turn": "{turn}"}], "flag": True}
    check_json_placeholders(value)
    assert fill_json(value, VALUES) == {"{agent}": ["Check", 2, {"turn": "3"}], "flag": True}


def test_json_placeholders_are_checked_deep() -> None:
    with pytest.raises(ValueError, match=r"\{nope\} isn't a placeholder"):
        check_json_placeholders({"a": [{"b": "{nope}"}]})
