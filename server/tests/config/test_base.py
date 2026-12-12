from typing import Annotated

import pytest
from pydantic import Field, ValidationError

from horkos.config import ConfigModel
from tests.config.examples import errors


class Sample(ConfigModel):
    """A model for these tests."""

    name: str = "Acme"
    """The sample's name."""


def test_the_settings_are_exactly_these() -> None:
    assert ConfigModel.model_config == {
        "extra": "forbid",
        "frozen": True,
        "str_strip_whitespace": True,
        "validate_default": True,
        "use_attribute_docstrings": True,
    }


def test_an_unknown_key_is_refused() -> None:
    assert errors(Sample, {"nmae": "Acme"}) == [("nmae", "Extra inputs are not permitted")]


def test_a_model_is_frozen() -> None:
    sample = Sample()
    with pytest.raises(ValidationError, match="Instance is frozen"):
        sample.name = "Other"  # pyright: ignore[reportAttributeAccessIssue]


def test_whitespace_around_text_is_stripped() -> None:
    assert Sample(name="  Acme \n").name == "Acme"


def test_a_default_is_checked_like_any_value() -> None:
    class BadDefault(ConfigModel):
        """A model whose default breaks its own constraint."""

        count: Annotated[int, Field(ge=1)] = 0
        """A count."""

    assert errors(BadDefault, {}) == [("count", "Input should be greater than or equal to 1")]


def test_a_field_docstring_becomes_its_description() -> None:
    assert Sample.model_fields["name"].description == "The sample's name."
    assert Sample.model_json_schema()["properties"]["name"]["description"] == "The sample's name."
