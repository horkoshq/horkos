"""The reference page's "Models and effort levels" section, written from the capability table.

Each engine gets its models and their effort levels, or "no effort levels", its built-in presets,
its sources and the day they were checked. Nothing here names a model: it only lays out the table.
"""

from horkos.config.model_choice import CAPABILITIES, Capabilities, EngineFacts, has_efforts

_HEAD = """\
## Models and effort levels

What each engine accepts, from the capability table this Horkos ships. Engines start using these
settings in a later release. For a model newer than this table, add it under
[`models.extra_models`](#modelsextra_models).
"""


def models_section(table: Capabilities = CAPABILITIES) -> str:
    """The section, ending with a line break."""
    return "\n".join([_HEAD, *(_engine(engine) for engine in table.engines)])


def _code(words: tuple[str, ...] | list[str]) -> str:
    return ", ".join(f"`{word}`" for word in words)


def _engine(engine: EngineFacts) -> str:
    lines = [f"### Engine `{engine.kind}`", ""]
    if not engine.checks:
        lines += [
            "It runs no model, so it accepts any model and any effort, and checks nothing: "
            "switching a config to it never breaks the config. Its presets name placeholders.",
            "",
        ]
    elif not has_efforts(engine):
        lines += ["It has no effort levels: no model, preset or setting can carry an effort.", ""]
    else:
        lines += [f"Effort levels: {_code(engine.efforts)}.", ""]
    if engine.models:
        lines += ["| Model | Also called | Effort levels |", "| --- | --- | --- |"]
        for model in engine.models:
            efforts = _code(model.efforts) if model.efforts else "no effort levels"
            lines.append(f"| `{model.id}` | {_code(model.aliases) or '-'} | {efforts} |")
        lines.append("")
    lines += ["| Preset | Model | Effort |", "| --- | --- | --- |"]
    for preset in engine.presets:
        effort = f"`{preset.effort}`" if preset.effort is not None else "-"
        lines.append(f"| `{preset.name}` | `{preset.model}` | {effort} |")
    lines.append("")
    if engine.sources:
        sources = ", ".join(f"<{url}>" for url in engine.sources)
        lines.append(f"Read from {sources}, on {engine.checked}.")
    else:
        lines.append(f"Checked on {engine.checked}.")
    return "\n".join(lines) + "\n"
