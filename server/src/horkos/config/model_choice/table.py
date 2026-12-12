"""The capability table's types, the checks it passes at import, and the lookups the rest of
model_choice uses, so capabilities.py stays a plain list of facts.

Nothing outside this module looks inside an EngineFacts: ask it through these functions, and
ask has_efforts() whether an engine has effort levels at all.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class ExtraModelLike(Protocol):
    """A model the user added under models.extra_models: its name and its effort levels."""

    @property
    def name(self) -> str: ...
    @property
    def efforts(self) -> Sequence[str]: ...


@dataclass(frozen=True)
class ModelFacts:
    """One model an engine accepts: its full id, its other names, and its effort levels."""

    id: str
    aliases: tuple[str, ...]
    """Other names the engine accepts for it, such as opus. They stay as written in
    horkos.yaml: the engine maps them when it starts a session."""
    efforts: tuple[str, ...]
    """The effort levels it accepts, lowest first. () when it accepts none."""

    @property
    def names(self) -> tuple[str, ...]:
        """Every name it's known by: the aliases first, then the id."""
        return (*self.aliases, self.id)


@dataclass(frozen=True)
class PresetFacts:
    """A built-in preset: a model, and an effort where the engine has effort levels."""

    name: str
    model: str
    effort: str | None


@dataclass(frozen=True)
class EngineFacts:
    """What one engine kind accepts, where that was read, and when."""

    kind: str
    sources: tuple[str, ...]
    """The pages these facts were read from."""
    checked: str
    """The day they were last checked, as YYYY-MM-DD."""
    efforts: tuple[str, ...]
    """Every effort level the engine has, lowest first. () when it has none: then no model,
    preset or setting can carry an effort."""
    models: tuple[ModelFacts, ...]
    presets: tuple[PresetFacts, ...]
    checks: bool = True
    """False for an engine that accepts any model and any effort, and checks nothing."""

    def __post_init__(self) -> None:
        _check_engine(self)


@dataclass(frozen=True)
class Capabilities:
    """The whole table: one EngineFacts per engine kind, and the preset the default uses."""

    preset_names: tuple[str, ...]
    """The built-in presets every engine has, from the quickest to the most thorough."""
    default_preset: str
    """The preset models.default uses when horkos.yaml sets none."""
    engines: tuple[EngineFacts, ...] = field(default=())

    def __post_init__(self) -> None:
        kinds = [engine.kind for engine in self.engines]
        _require(len(set(kinds)) == len(kinds), f"an engine kind is listed twice: {kinds}")
        _require(self.default_preset in self.preset_names, "the default preset isn't built in")
        for engine in self.engines:
            names = tuple(preset.name for preset in engine.presets)
            _require(names == self.preset_names, f"{engine.kind} has the presets {names}")


def _require(condition: bool, problem: str) -> None:
    if not condition:
        raise ValueError(f"The capability table is wrong: {problem}.")


def _check_engine(engine: EngineFacts) -> None:
    where = engine.kind
    _require(_DATE.fullmatch(engine.checked) is not None, f"{where}'s date isn't YYYY-MM-DD")
    _require(all(url.startswith("https://") for url in engine.sources), f"{where}: a bad source")
    _require(bool(engine.sources) or not engine.checks, f"{where} has no source")
    names = [name for model in engine.models for name in model.names]
    _require(len(set(names)) == len(names), f"{where} lists a model name twice")
    for model in engine.models:
        _require(set(model.efforts) <= set(engine.efforts), f"{where}: {model.id}'s efforts")
        _require(_in_order(model.efforts, engine.efforts), f"{where}: {model.id}'s order")
    for preset in engine.presets:
        label = f"{where}'s preset {preset.name}"
        _require((preset.effort is not None) == has_efforts(engine), f"{label}: its effort")
        if engine.checks:
            _require(preset.model in names, f"{label}: an unknown model")
            _require(
                preset.effort in (*(efforts_of(engine, preset.model, ()) or ()), None),
                f"{label}: an effort its model doesn't accept",
            )


def _in_order(some: tuple[str, ...], every: tuple[str, ...]) -> bool:
    return list(some) == [each for each in every if each in some]


def engine_facts(table: Capabilities, kind: str) -> EngineFacts:
    """The facts of the engine `kind`. Raises KeyError for a kind the table doesn't list."""
    for engine in table.engines:
        if engine.kind == kind:
            return engine
    raise KeyError(kind)


def has_efforts(engine: EngineFacts) -> bool:
    """Whether the engine has effort levels at all. Some engines have none: ask this, never the
    efforts themselves."""
    return bool(engine.efforts)


def find_model(engine: EngineFacts, name: str) -> ModelFacts | None:
    """The model the engine knows by `name`, an id or an alias, or None."""
    return next((model for model in engine.models if name in model.names), None)


def accepts_model(engine: EngineFacts, name: str, extra: Iterable[ExtraModelLike]) -> bool:
    """Whether the engine accepts the model `name`, counting the user's extra models."""
    if not engine.checks or find_model(engine, name) is not None:
        return True
    return any(model.name == name for model in extra)


def efforts_of(
    engine: EngineFacts, name: str, extra: Iterable[ExtraModelLike]
) -> tuple[str, ...] | None:
    """The effort levels the model `name` accepts, () for none, or None when the engine accepts
    any effort for it, as an engine that checks nothing does."""
    if not engine.checks:
        return None
    model = find_model(engine, name)
    if model is not None:
        return model.efforts
    return next((tuple(each.efforts) for each in extra if each.name == name), ())


def model_names(engine: EngineFacts) -> list[str]:
    """Every name the engine accepts for a model: each model's aliases, then its id."""
    return [name for model in engine.models for name in model.names]


def known_model_names(table: Capabilities) -> list[str]:
    """Every model name any engine in the table accepts, once each, in the table's order."""
    return list(dict.fromkeys(name for engine in table.engines for name in model_names(engine)))
