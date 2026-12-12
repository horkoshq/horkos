"""The models section: the model and effort level each agent runs at, chosen in layers.

This file holds the shape only. Which models and efforts are valid depends on the engine, and is
checked in horkos.config.model_choice, against the capability table.
"""

from typing import Annotated, cast

from pydantic import AfterValidator, Field
from pydantic.config import JsonDict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel
from horkos.config.model_choice.capabilities import CAPABILITIES
from horkos.config.types import EffortLevel, Identifier, ModelName, PresetName


class Choice(ConfigModel):
    """A model and an effort level, each chosen through a preset, set on its own, or both. A part
    this sets passes over the one from the layer before; a part it leaves out is passed on."""

    preset: PresetName | None = Field(default=None, examples=["fast"])
    """A preset's name: a built-in one, fast, balanced or deep, or one of yours. It brings a model
    and, where the engine has effort levels, an effort."""

    model: ModelName | None = Field(default=None, examples=["opus"])
    """The model, as the engine names it, such as opus. It beats the preset's."""

    effort: EffortLevel | None = Field(default=None, examples=["high"])
    """The effort level, such as high. It beats the preset's. Some engines have no effort
    levels, and then it can't be set."""


class Preset(ConfigModel):
    """A preset of yours: a model and, where the engine has effort levels, an effort."""

    model: ModelName = Field(examples=["opus"])
    """The preset's model, as the engine names it."""

    effort: EffortLevel | None = Field(default=None, examples=["xhigh"])
    """The preset's effort level. Required when the engine has effort levels, and refused when
    it has none."""


class ExtraModel(ConfigModel):
    """A model newer than this Horkos, for the configured engine, and its effort levels."""

    name: ModelName = Field(examples=["claude-new-1"])
    """The model's name, exactly as the engine takes it."""

    efforts: tuple[EffortLevel, ...] = Field(examples=[["low", "medium", "high"]])
    """The effort levels it accepts. Leave the list empty for an engine with no effort levels."""


def _names_are_ids(schema: JsonDict) -> None:
    """Pydantic writes a mapping whose names follow a pattern as patternProperties, which lets a
    name that breaks the pattern through. propertyNames checks every name, as the loader does,
    and additionalProperties every value."""
    patterns = cast(JsonDict, schema.pop("patternProperties"))
    ((pattern, value),) = patterns.items()
    names = cast(JsonDict, schema.get("propertyNames", {}))
    schema["propertyNames"] = {"pattern": pattern, **names}
    schema["additionalProperties"] = value


def _check_default(choice: Choice) -> Choice:
    if choice.preset is None and choice.model is None:
        raise PydanticCustomError(
            "default_without_model",
            "The default chooses no model. Set its preset, such as {preset}, or its model.",
            {"preset": CAPABILITIES.default_preset},
        )
    return choice


DEFAULT_RULE_SCHEMA: JsonDict = {
    "anyOf": [
        {"required": ["preset"], "properties": {"preset": {"type": "string"}}},
        {"required": ["model"], "properties": {"model": {"type": "string"}}},
    ]
}
"""_check_default in JSON Schema: the default sets a preset or a model."""


class ModelsSection(ConfigModel):
    """The model and effort level each agent runs at. Each part is chosen in layers, each over the
    one before: the default, then the agent's role, then the agent. Engines start using these
    settings in a later release."""

    default: Annotated[Choice, AfterValidator(_check_default)] = Field(
        default_factory=lambda: Choice(preset=CAPABILITIES.default_preset),
        json_schema_extra=DEFAULT_RULE_SCHEMA,
    )
    """The project's choice, for every agent: a preset, a model, an effort, or a mix. It must
    choose a model, through its preset or its model. Left out, it's the preset balanced."""

    presets: dict[Identifier, Preset] = Field(
        default_factory=dict[str, Preset],
        examples=[{"careful": {"model": "opus", "effort": "xhigh"}}],
        json_schema_extra=_names_are_ids,
    )
    """Your presets, by name, beside the built-in fast, balanced and deep. A preset of yours with
    a built-in preset's name replaces it."""

    roles: dict[Identifier, Choice] = Field(
        default_factory=dict[str, Choice],
        examples=[{"reviewer": {"preset": "careful"}}],
        json_schema_extra=_names_are_ids,
    )
    """A choice for every agent that follows a role, by the role file's name without .md: the
    role in roles/reviewer.md is reviewer."""

    extra_models: tuple[ExtraModel, ...] = Field(
        default=(), examples=[[{"name": "claude-new-1", "efforts": ["low", "medium", "high"]}]]
    )
    """Models newer than this Horkos, for the configured engine. A model it already knows
    can't be added again."""
