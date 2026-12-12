"""horkos config models: the model and effort each agent runs at, and where each came from.

One aligned line per agent, then the default and the engine. An engine with no effort levels
says so once, in that last line, rather than on every agent's.
"""

from horkos.config import (
    Choice,
    LoadedConfig,
    Resolved,
    SetBy,
    engine_facts,
    has_efforts,
    resolve,
    set_by_words,
    table_in_use,
)
from horkos.config.commands.options import ConfigOption
from horkos.config.commands.validate import load, shown, source_data
from horkos.output import Console, JsonValue

NO_EFFORT_LEVELS = "none (this engine has no effort levels)"
ENGINE_DEFAULT = "engine default"
"""The effort column when no layer set one: the engine runs at its own level."""


def models_command(out: Console, config: ConfigOption = None) -> None:
    loaded = load(out, config)
    settings = loaded.config
    efforts = has_efforts(engine_facts(table_in_use(), settings.engine.kind))
    resolved = [resolve(settings, agent.id) for agent in settings.agents]
    if out.json_mode:
        out.json(
            {
                "ok": True,
                "file": shown(loaded.file),
                "engine": settings.engine.kind,
                "has_efforts": efforts,
                "default": _choice_data(settings.models.default),
                "agents": [_agent_data(loaded, each) for each in resolved],
            }
        )
        return
    out.facts([_line(loaded, each, efforts) for each in resolved])
    summary = f"Default: {_choice_words(settings.models.default)}. Engine: {settings.engine.kind}."
    if not efforts:
        summary += f" Effort: {NO_EFFORT_LEVELS}."
    out.summary(summary)


def _line(loaded: LoadedConfig, resolved: Resolved, efforts: bool) -> list[str]:
    """id, model, effort when the engine has effort levels, and where they came from."""
    model_from = _from_words(loaded, resolved.model_set_by)
    if not efforts:
        return [resolved.agent, resolved.model, f"model from {model_from}"]
    if resolved.effort_set_by is None:
        words = f"model from {model_from}, effort left to the engine"
        return [resolved.agent, resolved.model, ENGINE_DEFAULT, words]
    if resolved.effort_set_by == resolved.model_set_by:
        words = f"model and effort from {model_from}"
    else:
        words = (
            f"model from {model_from}, effort from {_from_words(loaded, resolved.effort_set_by)}"
        )
    return [resolved.agent, resolved.model, resolved.effort or "", words]


def _from_words(loaded: LoadedConfig, set_by: SetBy) -> str:
    """Where a part came from, with its place when a file, variable or flag set it:
    the reviewer role's preset careful (horkos.yaml:14:15)."""
    words = set_by_words(set_by)
    source = loaded.source_of(set_by.key) if set_by.key is not None else None
    return words if source is None or source.kind == "default" else f"{words} ({source})"


def _choice_words(choice: Choice) -> str:
    """A choice's parts in words: preset balanced, or model opus, effort high."""
    parts = [(name, getattr(choice, name)) for name in ("preset", "model", "effort")]
    return ", ".join(f"{name} {value}" for name, value in parts if value is not None)


def _choice_data(choice: Choice) -> dict[str, JsonValue]:
    return {"preset": choice.preset, "model": choice.model, "effort": choice.effort}


def _set_by_data(loaded: LoadedConfig, set_by: SetBy | None) -> JsonValue:
    if set_by is None:
        return None
    source = loaded.source_of(set_by.key) if set_by.key is not None else None
    return {
        "layer": set_by.layer,
        "role": set_by.role,
        "preset": set_by.preset,
        "key": set_by.key,
        "source": source_data(source),
    }


def _agent_data(loaded: LoadedConfig, resolved: Resolved) -> JsonValue:
    """One agent as --json prints it: effort and effort_from are null when there's none."""
    return {
        "id": resolved.agent,
        "model": resolved.model,
        "model_from": _set_by_data(loaded, resolved.model_set_by),
        "effort": resolved.effort,
        "effort_from": _set_by_data(loaded, resolved.effort_set_by),
    }
