"""The values a loaded config holds, one row per key path, with where each was set."""

from typing import Any

from horkos.config import NAME_PART, KeyPath, LoadedConfig, Source, facts_pattern, value_text
from horkos.config.commands.validate import source_data
from horkos.output import JsonValue

type Row = tuple[str, Any, Source]
"""A key path, such as agents[1].role, its value and where it was set."""


def value_rows(loaded: LoadedConfig, key: str | None = None) -> list[Row]:
    """Every single value at or under `key`, such as server, agents[1] or agents[].role, or
    every one in the config when `key` is None."""
    data = loaded.config.model_dump(mode="json")
    rows: list[Row] = []
    for path, source in loaded.sources.items():
        text, value = str(path), _value_at(data, path)
        if not isinstance(value, dict | list) and (key is None or _under(text, key)):
            rows.append((text, value, source))
    return rows


def _under(path: str, key: str) -> bool:
    """Whether `path` is `key` or below it; agents[].role takes the role of every agent, and
    models.presets.<name>.model the model of every preset."""
    if "[]" in key or NAME_PART in key:
        path = facts_pattern(path)
    return path == key or path.startswith((f"{key}.", f"{key}["))


def _value_at(data: Any, path: KeyPath) -> Any:
    for part in path.parts:
        data = data[part]
    return data


def rows_data(rows: list[Row]) -> list[JsonValue]:
    """The rows as --json prints them."""
    return [{"key": key, "value": value, "source": source_data(s)} for key, value, s in rows]


def row_lines(rows: list[Row]) -> list[tuple[str, str, str]]:
    """The rows as aligned lines print them: key path, value, source."""
    return [(key, value_text(value), str(source)) for key, value, source in rows]
