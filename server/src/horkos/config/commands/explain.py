"""horkos config explain: what a key of horkos.yaml means, its value, and where it was set.

Every word about a key comes from config_facts(), which reads the schema, so explain says what
the reference page and an editor's hover say.
"""

import difflib
from typing import Annotated

import typer

from horkos.config import (
    CONFIG_NAME,
    NAME_PART,
    SECTIONS_BY_NAME,
    KeyFacts,
    LoadedConfig,
    config_facts,
    facts_pattern,
    find_facts,
    value_text,
)
from horkos.config.commands.options import ConfigOption
from horkos.config.commands.validate import load, shown, source_data
from horkos.config.commands.values import row_lines, rows_data, value_rows
from horkos.output import Console, ExitCode, JsonValue

KeyArgument = Annotated[
    str | None,
    typer.Argument(
        help="The key to explain, such as server.port or agents[1].role. Without it, every key "
        "is listed with its value and where it was set.",
        show_default=False,
    ),
]
DefaultsOption = Annotated[
    bool,
    typer.Option(
        "--defaults", help="Explain from the schema alone, with no horkos.yaml: defaults only."
    ),
]


def explain_command(
    out: Console,
    key: KeyArgument = None,
    config: ConfigOption = None,
    defaults: DefaultsOption = False,
) -> None:
    facts = config_facts()
    found = _facts_for(out, key, facts) if key is not None else None
    loaded = None if defaults else load(out, config)
    if key is None or found is None:
        _list(out, loaded, facts)
        return
    rows = value_rows(loaded, key) if loaded is not None else []
    written = "[]" not in key and NAME_PART not in key
    single = found.path == facts_pattern(key) and written and not found.holds_keys
    if loaded is not None and not rows and not (single and found.only_when):
        out.fail(
            f"{shown(loaded.file)} has no {key}.",
            "run horkos config explain to list every key it has.",
            ExitCode.USAGE,
        )
    document: dict[str, JsonValue] = {"ok": True, **_facts_data(found)}
    value_lines: list[tuple[str, str]] = []
    if single and loaded is not None and rows:
        _, value, source = rows[0]
        document |= {"key": key, "value": value, "source": source_data(source)}
        value_lines = [("Value", value_text(value)), ("Source", str(source))]
    elif single and loaded is not None:  # A setting of another engine kind than this one.
        document |= {"key": key, "value": None, "source": None}
        value_lines = [("Value", f"not used: it applies only when {found.only_when}")]
    elif loaded is not None:
        document["keys"] = rows_data(rows)
    if out.json_mode:
        out.json(document)
        return
    out.facts(_fact_lines(found, key if single else found.path, value_lines))
    if not single and rows:
        out.heading(f"Values under {key}")
        out.facts(row_lines(rows))


def _facts_for(out: Console, key: str, facts: tuple[KeyFacts, ...]) -> KeyFacts:
    """The facts for `key`, or for the list or the sections by name `key` is an item of; a usage
    error for no key."""
    pattern = facts_pattern(key)
    found = (
        find_facts(pattern, facts)
        or find_facts(pattern.removesuffix("[]"), facts)
        or find_facts(pattern.removesuffix(f".{NAME_PART}"), facts)
    )
    if found is not None:
        return found
    close = difflib.get_close_matches(pattern, [each.path for each in facts], n=1, cutoff=0.5)
    hint = f"did you mean {close[0]}? " if close else ""
    out.fail(
        f"{CONFIG_NAME} has no key {key}.",
        f"{hint}Run horkos config explain --defaults to list every key.",
        ExitCode.USAGE,
    )


def _fact_lines(
    facts: KeyFacts, key: str, value_lines: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    """What explain prints about one key, in this order: what it means, its type and rules,
    its default, its value and source when a config was loaded, and its variable."""
    kind = ", ".join([facts.type, *facts.limits])
    lines = [("Key", key), ("Meaning", facts.description), ("Type", kind)]
    if facts.allowed:
        lines.append(("Allowed", ", ".join(value_text(value) for value in facts.allowed)))
    lines += [("Rule", rule) for rule in facts.rules]
    if facts.has_default:
        lines.append(("Default", value_text(facts.default)))
    else:
        lines.append(("Required", "yes" if facts.required else "no"))
    if facts.only_when:
        lines.append(("Only when", facts.only_when))
    lines += value_lines
    if not facts.holds_keys or facts.type in ("list", SECTIONS_BY_NAME):
        lines.append(("Environment", facts.environment or "not settable from the environment"))
    return lines


def _facts_data(facts: KeyFacts) -> dict[str, JsonValue]:
    """One key's facts as --json prints them."""
    return {
        "key": facts.path,
        "description": facts.description,
        "type": facts.type,
        "limits": list(facts.limits),
        "allowed": list(facts.allowed),
        "rules": list(facts.rules),
        "required": facts.required,
        "default": facts.default if facts.has_default else None,
        "only_when": facts.only_when or None,
        "environment": facts.environment,
    }


def _list(out: Console, loaded: LoadedConfig | None, facts: tuple[KeyFacts, ...]) -> None:
    """Every key: with its value and source, or with --defaults, its default."""
    if loaded is not None:
        rows = value_rows(loaded)
        if out.json_mode:
            out.json({"ok": True, "file": shown(loaded.file), "keys": rows_data(rows)})
        else:
            out.facts(row_lines(rows))
        return
    singles = [each for each in facts if not each.holds_keys]
    if out.json_mode:
        out.json({"ok": True, "keys": [_facts_data(each) for each in singles]})
        return
    out.facts([(each.path, _default_text(each)) for each in singles])


def _default_text(facts: KeyFacts) -> str:
    """The default as --defaults lists it, or whether the key is required."""
    if facts.has_default:
        return value_text(facts.default)
    return "required" if facts.required else "optional"
