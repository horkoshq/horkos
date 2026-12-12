"""resolve(): each part through the layers, with where it came from."""

from typing import Any

import pytest

from horkos.config import Choice, HorkosConfig, Resolved, SetBy, resolve, set_by_words, using_table
from tests.config.examples import minimal
from tests.config.model_choice.tables import SECOND


def config(models: dict[str, Any] | None = None, **agent: Any) -> HorkosConfig:
    data = minimal()
    data["agents"][0] |= agent
    if models is not None:
        data["models"] = models
    return HorkosConfig.model_validate(data)


def test_the_default_preset_brings_both_parts() -> None:
    with using_table(SECOND):
        resolved = resolve(config(), "reviewer")
    by = SetBy("default", "models.default.preset", "balanced")
    assert resolved == Resolved("reviewer", "big", by, "low", by)


def test_each_layer_beats_the_one_before_part_by_part() -> None:
    models = {"default": {"preset": "fast"}, "roles": {"reviewer": {"model": "big"}}}
    with using_table(SECOND):
        resolved = resolve(config(models, effort="high"), "reviewer")
    assert resolved.model == "big"
    assert resolved.model_set_by == SetBy("role", "models.roles.reviewer.model", role="reviewer")
    assert resolved.effort == "high"
    assert resolved.effort_set_by == SetBy("agent", "agents[0].effort")


def test_a_part_beside_a_preset_beats_the_presets() -> None:
    models = {"presets": {"careful": {"model": "big", "effort": "high"}}}
    with using_table(SECOND):
        resolved = resolve(config(models, preset="careful", effort="low"), "reviewer")
    assert (resolved.model, resolved.effort) == ("big", "low")
    assert resolved.model_set_by == SetBy("agent", "agents[0].preset", "careful")
    assert resolved.effort_set_by == SetBy("agent", "agents[0].effort")


def test_a_preset_of_yours_replaces_a_built_in_one() -> None:
    models = {"presets": {"balanced": {"model": "small", "effort": "low"}}}
    with using_table(SECOND):
        assert resolve(config(models), "reviewer").model == "small"


def test_the_runtime_choice_beats_every_layer() -> None:
    with using_table(SECOND):
        cfg = config(model="small")
        resolved = resolve(cfg, "reviewer", Choice(preset="deep"))
    assert (resolved.model, resolved.effort) == ("big", "high")
    assert resolved.model_set_by == SetBy("runtime", None, "deep")
    assert set_by_words(resolved.model_set_by) == "the runtime choice's preset deep"


def test_a_model_with_no_effort_set_leaves_the_effort_to_the_engine() -> None:
    with using_table(SECOND):
        resolved = resolve(config({"default": {"model": "big"}}), "reviewer")
    assert (resolved.effort, resolved.effort_set_by) == (None, None)


def test_an_engine_with_no_effort_levels_gives_no_effort_and_never_fails() -> None:
    with using_table(SECOND):
        cfg = HorkosConfig.model_validate(minimal() | {"engine": {"kind": "managed-agents"}})
        resolved = resolve(cfg, "reviewer")
        # A runtime choice with an effort is dropped, not refused, on such an engine.
        runtime = resolve(cfg, "reviewer", Choice(effort="high"))
    assert resolved == Resolved(
        "reviewer", "flat", SetBy("default", "models.default.preset", "balanced"), None, None
    )
    assert (runtime.effort, runtime.effort_set_by) == (None, None)


def test_aliases_stay_as_written() -> None:
    assert resolve(config(model="opus"), "reviewer").model == "opus"


def test_an_unknown_agent_or_preset_is_a_key_error() -> None:
    with pytest.raises(KeyError):
        resolve(config(), "builder")
    with pytest.raises(KeyError):
        resolve(config(), "reviewer", Choice(preset="turbo"))


@pytest.mark.parametrize(
    ("set_by", "words"),
    [
        (SetBy("default", "models.default.model"), "the default"),
        (SetBy("default", "models.default.preset", "fast"), "the default's preset fast"),
        (
            SetBy("role", "models.roles.api.preset", "careful", "api"),
            "the api role's preset careful",
        ),
        (SetBy("role", "models.roles.api.effort", role="api"), "the api role"),
        (SetBy("agent", "agents[0].effort"), "the agent"),
        (SetBy("runtime", None), "the runtime choice"),
    ],
)
def test_where_a_part_came_from_in_words(set_by: SetBy, words: str) -> None:
    assert set_by_words(set_by) == words
