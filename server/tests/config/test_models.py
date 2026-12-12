"""The models section's shape: Choice, Preset and ExtraModel, and an agent's own choice."""

from typing import Any

import pytest

from horkos.config import CAPABILITIES, Agent, Choice, ExtraModel, ModelsSection, Preset
from tests.config.examples import errors


def test_every_part_of_a_choice_is_optional() -> None:
    assert Choice() == Choice(preset=None, model=None, effort=None)
    assert Choice.model_validate({"preset": "fast", "model": "opus", "effort": "high"}).effort == (
        "high"
    )


def test_the_default_is_the_default_preset() -> None:
    section = ModelsSection()
    assert section.default == Choice(preset=CAPABILITIES.default_preset)
    assert (section.presets, section.roles, section.extra_models) == ({}, {}, ())
    assert CAPABILITIES.default_preset in (ModelsSection.model_fields["default"].description or "")


def test_the_default_must_choose_a_model() -> None:
    assert errors(ModelsSection, {"default": {"effort": "high"}}) == [
        ("default", "The default chooses no model. Set its preset, such as balanced, or its model.")
    ]
    assert ModelsSection.model_validate({"default": {"model": "opus"}}).default.model == "opus"


@pytest.mark.parametrize("name", ["an opus", "op\tus", "a\nb"])
def test_a_model_name_has_no_spaces(name: str) -> None:
    assert errors(Choice, {"model": name}) == [
        (
            "model",
            f"{name} isn't a model name: a model's name has no spaces in it. "
            "Write it as the engine does, such as opus.",
        )
    ]


def test_spaces_around_a_model_name_are_trimmed() -> None:
    assert Choice(model=" opus\t").model == "opus"


def test_a_model_name_is_1_to_100_characters() -> None:
    assert Choice(model="m" * 100).model == "m" * 100
    assert errors(Choice, {"model": "m" * 101})[0][0] == "model"
    assert errors(Choice, {"model": ""})[0][0] == "model"


@pytest.mark.parametrize("effort", ["High", "x-high", "h2", "very high"])
def test_an_effort_is_one_lowercase_word(effort: str) -> None:
    assert errors(Choice, {"effort": effort}) == [
        (
            "effort",
            f"{effort} isn't an effort level: write it as one lowercase word, such as high.",
        )
    ]


def test_a_preset_name_is_an_id() -> None:
    assert errors(Choice, {"preset": "Fast"})[0][0] == "preset"


def test_a_preset_of_yours_needs_a_model() -> None:
    assert errors(Preset, {"effort": "high"}) == [("model", "Field required")]
    assert Preset(model="opus").effort is None


def test_names_of_presets_and_roles_are_ids() -> None:
    found = errors(ModelsSection, {"presets": {"Careful": {"model": "opus"}}})
    assert found[0][0] == "presets.Careful.[key]"
    assert (
        errors(ModelsSection, {"roles": {"api_reviewer": {}}})[0][0] == "roles.api_reviewer.[key]"
    )


def test_an_extra_model_states_its_efforts() -> None:
    assert errors(ExtraModel, {"name": "new-3"}) == [("efforts", "Field required")]
    assert ExtraModel(name="new-3", efforts=()).efforts == ()


def test_an_agent_has_the_three_parts_of_a_choice_with_the_same_types() -> None:
    agent: dict[str, Any] = {"id": "api", "role": "roles/api.md"}
    assert Agent.model_validate(agent).effort is None
    for name in ("preset", "model", "effort"):
        assert Agent.model_fields[name].annotation == Choice.model_fields[name].annotation
        assert Agent.model_fields[name].metadata == Choice.model_fields[name].metadata
    assert errors(Agent, agent | {"effort": "High"})[0][0] == "effort"
