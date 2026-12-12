"""check_choices(): the rules on models and efforts that need the engine and the capability table.

HorkosConfig's validator runs it after the other rules that span sections, and it stops at the
first rule broken. Each problem points at the exact key that set the bad part. Every agent is
resolved once and the result checked, so a bad combination made across layers names both places.
"""

from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING

from horkos.config.model_choice.in_use import table_in_use
from horkos.config.model_choice.problems import (
    effort_not_accepted,
    effort_without_levels,
    fail,
    join,
    unknown_model,
)
from horkos.config.model_choice.resolve import (
    LayerChoice,
    Resolved,
    preset_parts,
    resolve,
    set_by_words,
)
from horkos.config.model_choice.roles import check_roles
from horkos.config.model_choice.table import (
    EngineFacts,
    ExtraModelLike,
    accepts_model,
    efforts_of,
    engine_facts,
    find_model,
    has_efforts,
)

if TYPE_CHECKING:
    from horkos.config.root import HorkosConfig


def check_choices(config: "HorkosConfig") -> None:
    """Check every model and effort in the config against its engine."""
    engine = engine_facts(table_in_use(), config.engine.kind)
    extra = config.models.extra_models
    layers = list(_every_layer(config))
    _check_extra_models(extra, engine)
    if not has_efforts(engine):
        _check_no_effort_is_set(config, layers, engine)
    _check_your_presets(config, engine)
    _check_preset_names(config, layers)
    check_roles(config)
    for layer in layers:
        model = layer.choice.model
        if model is not None and not accepts_model(engine, model, extra):
            unknown_model(engine, model, layer.set_by("model").key)
    for agent in config.agents:
        _check_effort(resolve(config, agent.id), engine, extra)


def _every_layer(config: "HorkosConfig") -> Iterator[LayerChoice]:
    """Every choice in horkos.yaml: the default, each role's, then each agent's."""
    yield LayerChoice(config.models.default, "default", "models.default")
    for name, choice in config.models.roles.items():
        yield LayerChoice(choice, "role", f"models.roles.{name}", name)
    for index, agent in enumerate(config.agents):
        yield LayerChoice(agent, "agent", f"agents[{index}]")


def _check_extra_models(extra: Sequence[ExtraModelLike], engine: EngineFacts) -> None:
    for index, model in enumerate(extra):
        if find_model(engine, model.name) is not None:
            fail(
                "extra_model_known",
                "The {kind} engine already knows the model {model}. "
                "Remove it from models.extra_models.",
                f"models.extra_models[{index}].name",
                kind=engine.kind,
                model=model.name,
            )


def _check_no_effort_is_set(
    config: "HorkosConfig", layers: list[LayerChoice], engine: EngineFacts
) -> None:
    """For an engine with no effort levels: the first key that sets an effort anyway."""
    models = config.models
    keys = [layer.set_by("effort").key for layer in layers if layer.choice.effort is not None]
    keys += [f"models.presets.{name}.effort" for name, p in models.presets.items() if p.effort]
    keys += [
        f"models.extra_models[{index}].efforts"
        for index, model in enumerate(models.extra_models)
        if model.efforts
    ]
    if keys:
        effort_without_levels(engine, keys[0])


def _check_your_presets(config: "HorkosConfig", engine: EngineFacts) -> None:
    extra = config.models.extra_models
    for name, preset in config.models.presets.items():
        key = f"models.presets.{name}"
        if not accepts_model(engine, preset.model, extra):
            unknown_model(engine, preset.model, f"{key}.model")
        if preset.effort is None and has_efforts(engine) and engine.checks:
            fail(
                "preset_without_effort",
                "The {kind} engine has effort levels, so a preset needs one for it. "
                "Add effort to the preset {preset}.",
                key,
                kind=engine.kind,
                preset=name,
            )
        accepted = efforts_of(engine, preset.model, extra)
        if preset.effort is not None and accepted is not None and preset.effort not in accepted:
            where = f"{preset.model}, this preset's model"
            effort_not_accepted(
                preset.effort, where, accepted, f"{key}.effort", "Choose one of them."
            )


def _check_preset_names(config: "HorkosConfig", layers: list[LayerChoice]) -> None:
    presets = preset_parts(config)
    for layer in layers:
        name = layer.choice.preset
        if name is not None and name not in presets:
            fail(
                "unknown_preset",
                "There's no preset {preset}. The presets are {presets}. "
                "Use one of them, or add {preset} under models.presets.",
                layer.set_by("preset").key,
                preset=name,
                presets=join(sorted(presets)),
            )


def _check_effort(resolved: Resolved, engine: EngineFacts, extra: Sequence[ExtraModelLike]) -> None:
    """The effort an agent ends with is one its final model has."""
    set_by = resolved.effort_set_by
    accepted = efforts_of(engine, resolved.model, extra)
    if resolved.effort is None or set_by is None or accepted is None:
        return
    if resolved.effort not in accepted:
        # Only the layers in horkos.yaml are checked, so the model's key is always there.
        by = resolved.model_set_by
        where = f"{resolved.model}, the model {set_by_words(by)} sets at {by.key}"
        fix = "Choose one of them here, or set an effort beside the model."
        effort_not_accepted(resolved.effort, where, accepted, set_by.key, fix)
