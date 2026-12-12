"""Read the dependency licence policy, `.horkos/licenses.toml`.

The policy has four parts, described in the file itself:

- `allow`: the SPDX licence identifiers a dependency may be under.
- `aliases`: free-text licence strings, such as `Apache 2.0` or a Python licence classifier,
  mapped to the SPDX expression they mean.
- `exceptions`: a package whose licence string fails the policy but is accepted, with the reason.
- `sources`: where the dependencies come from, one per ecosystem, with the format of its inventory
  and the command that writes it.

Unknown keys are errors, so a misspelt key cannot silently turn a rule off.
"""

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from horkos.checks import spdx
from horkos.checks.files import ConfigError, without_bom

LICENSE_POLICY = Path(".horkos") / "licenses.toml"

PYTHON_ENVIRONMENT = "python-environment"
PNPM_LICENSES_JSON = "pnpm-licenses-json"
CARGO_METADATA = "cargo-metadata"
FORMATS = (PYTHON_ENVIRONMENT, PNPM_LICENSES_JSON, CARGO_METADATA)

# The formats that read the environment `horkos` runs in, and so take no command.
NO_COMMAND = frozenset({PYTHON_ENVIRONMENT})


class PolicyError(ConfigError):
    """The policy file is missing, is not valid TOML, or breaks its schema."""

    fix = f"correct {LICENSE_POLICY.as_posix()}: the comments in it describe each key."


@dataclass(frozen=True, slots=True)
class PackageException:
    """A package whose licence string is accepted although it fails the policy."""

    package: str
    license: str
    reason: str


@dataclass(frozen=True, slots=True)
class Source:
    """One inventory of dependencies: its name, its format, and the command that writes it."""

    name: str
    format: str
    command: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Policy:
    """The whole policy, validated."""

    allow: tuple[str, ...]
    aliases: Mapping[str, str]
    exceptions: tuple[PackageException, ...]
    sources: tuple[Source, ...]

    def is_allowed(self, identifier: str) -> bool:
        """Return whether a licence identifier is on the allow list, ignoring case."""
        return identifier.casefold() in {allowed.casefold() for allowed in self.allow}


def _error(where: str, reason: str) -> PolicyError:
    return PolicyError(f"{LICENSE_POLICY.as_posix()}: {where}: {reason}")


def _string(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _error(where, "must be a non-empty string")
    return value


def _table(value: object, where: str, keys: set[str], required: set[str]) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _error(where, "must be a table")
    table = cast(dict[str, object], value)
    unknown = sorted(set(table) - keys)
    if unknown:
        raise _error(where, f"unknown key {unknown[0]!r}")
    missing = sorted(required - set(table))
    if missing:
        raise _error(where, f"missing key {missing[0]!r}")
    return table


def _list(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        raise _error(where, "must be an array")
    return cast(list[object], value)


def _allow(value: object) -> tuple[str, ...]:
    allow: list[str] = []
    for index, item in enumerate(_list(value, "allow")):
        identifier = _string(item, f"allow[{index}]").strip()
        if not spdx.is_identifier(identifier):
            raise _error(f"allow[{index}]", f"{identifier!r} is not one SPDX licence identifier")
        if identifier.casefold() in {seen.casefold() for seen in allow}:
            raise _error(f"allow[{index}]", f"{identifier!r} is listed twice")
        allow.append(identifier)
    return tuple(allow)


def _aliases(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        raise _error("aliases", "must be a table")
    aliases: dict[str, str] = {}
    for key, target in cast(dict[str, object], value).items():
        where = f"aliases.{key!r}"
        expression = _string(target, where)
        try:
            spdx.parse(expression)
        except spdx.SpdxError as error:
            raise _error(where, f"{expression!r} is not an SPDX expression: {error}") from error
        aliases[key.strip()] = expression
    return aliases


def _exceptions(value: object) -> tuple[PackageException, ...]:
    exceptions: list[PackageException] = []
    keys = {"package", "license", "reason"}
    for index, item in enumerate(_list(value, "exceptions")):
        where = f"exceptions[{index}]"
        table = _table(item, where, keys, keys)
        exceptions.append(
            PackageException(
                package=_string(table["package"], f"{where}.package"),
                license=_string(table["license"], f"{where}.license"),
                reason=_string(table["reason"], f"{where}.reason"),
            )
        )
    return tuple(exceptions)


def _command(value: object, where: str) -> tuple[str, ...]:
    items = _list(value, where)
    if not items:
        raise _error(where, "must name a program")
    return tuple(_string(item, f"{where}[{index}]") for index, item in enumerate(items))


def _sources(value: object) -> tuple[Source, ...]:
    sources: list[Source] = []
    for index, item in enumerate(_list(value, "sources")):
        where = f"sources[{index}]"
        table = _table(item, where, {"name", "format", "command"}, {"name", "format"})
        name = _string(table["name"], f"{where}.name")
        if name in {source.name for source in sources}:
            raise _error(f"{where}.name", f"the source {name!r} is listed twice")
        source_format = _string(table["format"], f"{where}.format")
        if source_format not in FORMATS:
            raise _error(f"{where}.format", f"{source_format!r} is not one of {', '.join(FORMATS)}")
        if source_format in NO_COMMAND:
            if "command" in table:
                raise _error(
                    where, f"the {source_format} format reads this environment and takes no command"
                )
            command: tuple[str, ...] = ()
        elif "command" not in table:
            raise _error(where, f"the {source_format} format needs a command")
        else:
            command = _command(table["command"], f"{where}.command")
        sources.append(Source(name, source_format, command))
    if not sources:
        raise _error("sources", "must list at least one source")
    return tuple(sources)


def parse_policy(text: str) -> Policy:
    """Parse and validate the text of the policy. Raises `PolicyError` naming the bad key."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise PolicyError(f"{LICENSE_POLICY.as_posix()} is not valid TOML: {error}") from error
    keys = {"allow", "aliases", "exceptions", "sources"}
    table = _table(data, "the top level", keys, {"allow", "sources"})
    return Policy(
        allow=_allow(table["allow"]),
        aliases=_aliases(table.get("aliases", {})),
        exceptions=_exceptions(table.get("exceptions", [])),
        sources=_sources(table["sources"]),
    )


def load_policy(root: Path) -> Policy:
    """Read and validate the policy in the repository at `root`."""
    path = root / LICENSE_POLICY
    try:
        text = without_bom(path.read_bytes()).decode("utf-8")
    except FileNotFoundError as error:
        raise PolicyError(f"{LICENSE_POLICY.as_posix()} does not exist") from error
    except UnicodeDecodeError as error:
        raise PolicyError(f"{LICENSE_POLICY.as_posix()} is not valid UTF-8") from error
    return parse_policy(text)
