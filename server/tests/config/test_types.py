from typing import Any

import pytest
from pydantic import TypeAdapter

from horkos.config import DisplayName, Identifier
from tests.config.examples import errors

IDENTIFIER: TypeAdapter[Any] = TypeAdapter(Identifier)
DISPLAY_NAME: TypeAdapter[Any] = TypeAdapter(DisplayName)


@pytest.mark.parametrize("value", ["a", "dana", "reviewer-2", "a1-b2-c3", "x" * 32])
def test_an_identifier_accepts_a_lowercase_slug(value: str) -> None:
    assert IDENTIFIER.validate_python(value) == value


@pytest.mark.parametrize(
    "value", ["Dana", "2nd", "-dana", "dana-", "re--viewer", "re_viewer", "re viewer", "zoë"]
)
def test_an_identifier_refuses_anything_else(value: str) -> None:
    assert errors(IDENTIFIER, value) == [
        (
            "",
            f"{value} isn't a valid id. Use lowercase letters, digits and single hyphens, "
            "starting with a letter, such as dana or reviewer-2.",
        )
    ]


def test_an_identifier_has_1_to_32_characters() -> None:
    assert errors(IDENTIFIER, "") == [("", "String should have at least 1 character")]
    assert errors(IDENTIFIER, "x" * 33) == [("", "String should have at most 32 characters")]


@pytest.mark.parametrize("value", ["Acme", "Dana Ortiz", "Zoë Ångström", "x" * 64])
def test_a_display_name_accepts_readable_text(value: str) -> None:
    assert DISPLAY_NAME.validate_python(value) == value


def test_a_display_name_has_1_to_64_characters() -> None:
    assert errors(DISPLAY_NAME, "") == [("", "String should have at least 1 character")]
    assert errors(DISPLAY_NAME, "x" * 65) == [("", "String should have at most 64 characters")]


@pytest.mark.parametrize("value", ["Da\tna", "Da\nna", "Da\x00na", "Da\x1b[31mna", "Da\x7fna"])
def test_a_display_name_refuses_control_characters(value: str) -> None:
    assert errors(DISPLAY_NAME, value) == [
        ("", "Names can't hold control characters, such as tabs or line breaks. Remove them.")
    ]
