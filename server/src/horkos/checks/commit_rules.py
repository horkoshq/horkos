"""The commit rules in `.horkos/commits.toml`: the types, scopes, limits and exemptions.

`horkos check commit-title` reads them, for pull request titles and local commit messages alike.
Every key is required. A missing key, a value of the wrong kind or a key this module doesn't know is
a `ConfigError` that names the key, so a typo can't switch a rule off.
"""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from horkos.checks.files import ConfigError, without_bom

COMMIT_RULES = Path(".horkos/commits.toml")

# A type or scope is a lowercase word, possibly with digits and hyphens, so it can't hold `(`, `)`,
# `!`, `:` or a space and break the header it names.
_NAME = re.compile(r"[a-z][a-z0-9-]*")

_TABLE_KEYS = {
    "header": frozenset({"max-length"}),
    "description": frozenset({"lowercase-start", "no-trailing-period"}),
    "breaking": frozenset({"allow-bang"}),
}
_TOP_KEYS = frozenset({"scopes", "require-scope", "exempt-commit-patterns", "types", *_TABLE_KEYS})


@dataclass(frozen=True, slots=True)
class CommitRules:
    """The rules a commit header must follow, as `.horkos/commits.toml` sets them."""

    # Each type and what it is for, in file order.
    types: Mapping[str, str]
    scopes: tuple[str, ...]
    require_scope: bool
    max_length: int
    lowercase_start: bool
    no_trailing_period: bool
    allow_bang: bool
    # Searched for in the header of a local commit; a match exempts it from every rule.
    exempt_commit_patterns: tuple[re.Pattern[str], ...]


class _Reader:
    """Reads typed values out of the parsed file, raising a `ConfigError` that names the key."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.fix = f"correct {name}, then run the check again."

    def error(self, key: str, problem: str) -> ConfigError:
        return ConfigError(f"{self.name}: {key} {problem}", self.fix)

    def get(self, table: Mapping[str, object], key: str, path: str) -> object:
        if key not in table:
            raise self.error(path, "is missing")
        return table[key]

    def table(self, value: object, path: str, known: frozenset[str]) -> dict[str, object]:
        if not isinstance(value, dict):
            raise self.error(path, "must be a table")
        table = cast("dict[str, object]", value)
        for key in table:
            if key not in known:
                full = f"{path}.{key}" if path else key
                raise self.error(full, "is not a known key")
        return table

    def boolean(self, table: Mapping[str, object], key: str, path: str) -> bool:
        value = self.get(table, key, path)
        if not isinstance(value, bool):
            raise self.error(path, "must be true or false")
        return value

    def names(self, value: object, path: str) -> tuple[str, ...]:
        if not isinstance(value, list) or not value:
            raise self.error(path, "must be a non-empty list of names")
        names = cast("list[object]", value)
        for index, name in enumerate(names):
            if not isinstance(name, str) or not _NAME.fullmatch(name):
                raise self.error(f"{path}[{index}]", "must be a lowercase word, such as web")
        if len(set(names)) != len(names):
            raise self.error(path, "lists a name twice")
        return tuple(cast("list[str]", names))


def _types(reader: _Reader, value: object) -> dict[str, str]:
    if not isinstance(value, dict) or not value:
        raise reader.error("types", "must be a table of at least one type and its meaning")
    types: dict[str, str] = {}
    for name, meaning in cast("dict[str, object]", value).items():
        if not _NAME.fullmatch(name):
            raise reader.error(f"types.{name}", "is not a lowercase word, such as feat")
        if not isinstance(meaning, str) or not meaning.strip():
            raise reader.error(f"types.{name}", "must be a one-line meaning")
        if "\n" in meaning:
            raise reader.error(f"types.{name}", "must be one line")
        types[name] = meaning
    return types


def _max_length(reader: _Reader, header: Mapping[str, object]) -> int:
    value = reader.get(header, "max-length", "header.max-length")
    # A bool is an int in Python, so it is refused by name.
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise reader.error("header.max-length", "must be a whole number of 1 or more")
    return value


def _patterns(reader: _Reader, value: object) -> tuple[re.Pattern[str], ...]:
    path = "exempt-commit-patterns"
    if not isinstance(value, list):
        raise reader.error(path, "must be a list of regular expressions")
    patterns: list[re.Pattern[str]] = []
    for index, pattern in enumerate(cast("list[object]", value)):
        if not isinstance(pattern, str) or not pattern:
            raise reader.error(f"{path}[{index}]", "must be a non-empty regular expression")
        try:
            patterns.append(re.compile(pattern))
        except re.error as error:
            raise reader.error(
                f"{path}[{index}]", f"is not a valid regular expression: {error}"
            ) from error
    return tuple(patterns)


def parse_rules(text: str, name: str = COMMIT_RULES.as_posix()) -> CommitRules:
    """Parse the text of `.horkos/commits.toml`. `name` is how errors refer to the file."""
    reader = _Reader(name)
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{name} is not valid TOML: {error}", reader.fix) from error
    top = reader.table(data, "", _TOP_KEYS)
    tables = {
        key: reader.table(reader.get(top, key, key), key, known)
        for key, known in _TABLE_KEYS.items()
    }
    return CommitRules(
        types=_types(reader, reader.get(top, "types", "types")),
        scopes=reader.names(reader.get(top, "scopes", "scopes"), "scopes"),
        require_scope=reader.boolean(top, "require-scope", "require-scope"),
        max_length=_max_length(reader, tables["header"]),
        lowercase_start=reader.boolean(
            tables["description"], "lowercase-start", "description.lowercase-start"
        ),
        no_trailing_period=reader.boolean(
            tables["description"], "no-trailing-period", "description.no-trailing-period"
        ),
        allow_bang=reader.boolean(tables["breaking"], "allow-bang", "breaking.allow-bang"),
        exempt_commit_patterns=_patterns(
            reader, reader.get(top, "exempt-commit-patterns", "exempt-commit-patterns")
        ),
    )


def load_rules(root: Path) -> CommitRules:
    """Read and parse `.horkos/commits.toml` under the repository `root`."""
    path = root / COMMIT_RULES
    name = COMMIT_RULES.as_posix()
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ConfigError(
            f"can't read {name}: {error.strerror}",
            f"restore {name} from the main branch, then run the check again.",
        ) from error
    try:
        text = without_bom(data).decode()
    except UnicodeDecodeError as error:
        raise ConfigError(f"{name} is not valid UTF-8", f"correct {name}.") from error
    return parse_rules(text, name)
