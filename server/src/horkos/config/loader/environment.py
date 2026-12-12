"""Turns HORKOS_<SECTION>__<KEY> environment variables into overrides of horkos.yaml.

A variable is an override only if its name starts with HORKOS_ and holds a double underscore:
HORKOS_SERVER__PORT sets server.port. Each part matches a key's name in any case. Names with
single underscores only, such as HORKOS_NO_BANNER, are the tool's own settings and are left
alone. A value reads like one unquoted YAML 1.2 value, so 8800 is a number and true a bool;
quote it, as HORKOS_PROJECT__NAME="'3.10'", to keep it text. Lists, and mappings of names the
user chose, such as models.presets, can't be set this way.
"""

import difflib
from collections.abc import Mapping
from dataclasses import dataclass

from ruamel.yaml.error import YAMLError
from ruamel.yaml.events import NodeEvent, ScalarEvent

from horkos.config.loader.core_schema import Scalar, resolve_plain
from horkos.config.loader.errors import ConfigProblem
from horkos.config.loader.keys import Keys, ListOf, MapOf, Node, single_values
from horkos.config.loader.sources import KeyPath, Source
from horkos.config.loader.yaml_data import parse_events

PREFIX = "HORKOS_"
SEPARATOR = "__"
SECRET_WORDS = ("TOKEN", "KEY", "SECRET", "PASSWORD")
"""A variable whose name holds one of these is never shown with its value."""


@dataclass(frozen=True)
class Override:
    """One key path set by one environment variable."""

    path: KeyPath
    value: Scalar
    variable: str
    plain: str | None
    """The value's text, when it was read unquoted."""


def variable_for(path: KeyPath) -> str:
    """The variable that sets `path`, such as HORKOS_SERVER__PORT for server.port."""
    return PREFIX + SEPARATOR.join(str(part).upper() for part in path.parts)


def looks_secret(name: str) -> bool:
    """Whether a variable's name suggests it holds a secret, so its value is never shown."""
    return any(word in name.upper() for word in SECRET_WORDS)


def is_override(name: str) -> bool:
    """Whether a variable sets a key of horkos.yaml, rather than one of the tool's settings."""
    return name[: len(PREFIX)].upper() == PREFIX and SEPARATOR in name[len(PREFIX) :]


def read_environment(
    environ: Mapping[str, str], keys: Keys
) -> tuple[list[Override], list[ConfigProblem]]:
    """The overrides `environ` sets, and a problem for each variable that sets nothing."""
    overrides: list[Override] = []
    problems: list[ConfigProblem] = []
    set_by: dict[KeyPath, str] = {}
    for name in sorted(filter(is_override, environ)):
        target = _target(name, keys)
        if isinstance(target, KeyPath) and target in set_by:
            message = f"{set_by[target]} sets it too."
            target = _problem(name, target, message, "Unset one of them.", "environment_twice")
        if isinstance(target, ConfigProblem):
            problems.append(target)
            continue
        set_by[target] = name
        value = _value(environ[name])
        if value is None:
            message = "The value starts with a quote, but isn't one quoted value."
            fix = "Close the quote, or remove it to read the value as written."
            problems.append(_problem(name, target, message, fix, "environment_quote"))
        else:
            overrides.append(Override(target, value[0], name, value[1]))
    return overrides, problems


def _target(name: str, keys: Keys) -> KeyPath | ConfigProblem:
    path = KeyPath()
    node: Node = keys
    for part in name[len(PREFIX) :].split(SEPARATOR):
        if not isinstance(node, dict):
            break
        match = next((key for key in node if key.upper() == part.upper()), None)
        if match is None:
            return _unknown(name, keys)
        path = path.child(match)
        node = node[match]
    else:
        if node is None:
            return path
        if isinstance(node, dict):
            example = variable_for(single_values(node, path)[0])
            message = "This is a group of settings, not one setting."
            fix = f"Set one of them, such as {example}."
            return _problem(name, path, message, fix, "environment_group")
    if isinstance(node, ListOf):
        message = "This is a list, and lists can't be set from the environment."
        fix = f"Edit {path} in horkos.yaml instead."
        return _problem(name, path, message, fix, "environment_list")
    if isinstance(node, MapOf):
        message = "This holds settings by names you chose, which can't be set from the environment."
        fix = f"Edit {path} in horkos.yaml instead."
        return _problem(name, path, message, fix, "environment_named")
    return _unknown(name, keys)


def _unknown(name: str, keys: Keys) -> ConfigProblem:
    # Compared without the prefix, which every name shares and would make any two look alike.
    names = {variable_for(path)[len(PREFIX) :]: path for path in single_values(keys)}
    close = difflib.get_close_matches(name[len(PREFIX) :].upper(), names, n=1)
    if close:
        fix = f"Did you mean {PREFIX}{close[0]}, which sets {names[close[0]]}?"
    else:
        example = variable_for(KeyPath(("server", "port")))
        fix = f"Name a setting as HORKOS_<SECTION>__<KEY>, such as {example} for server.port."
    message = "This variable names no setting in horkos.yaml."
    return _problem(name, None, message, fix, "environment_unknown_key")


def _problem(name: str, path: KeyPath | None, message: str, fix: str, code: str) -> ConfigProblem:
    return ConfigProblem(path, Source.environment(name), message, fix, code)


def _value(text: str) -> tuple[Scalar, str | None] | None:
    """The value of a variable, and its text if unquoted. None for a broken quoted value."""
    text = text.strip()
    if not text.startswith(("'", '"')):
        return resolve_plain(text), text
    try:
        events = [e for e in parse_events(text) if isinstance(e, NodeEvent)]
    except YAMLError:
        return None
    match events:
        case [ScalarEvent(style="'" | '"', tag=None, value=str(value))]:
            return value, None
        case _:
            return None
