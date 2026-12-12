"""Reads the version of horkos.yaml's format and checks it, before anything else is checked.

load_config checks it on the file as read, so every line a problem names is a line of the file
on disk: an older file is refused, never migrated in memory. horkos config migrate reads it
with read_version, since an older file can't load.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath

from horkos.config.loader.errors import ConfigLoadError, ConfigProblem
from horkos.config.loader.find import find_config
from horkos.config.loader.keys import VERSION_KEY
from horkos.config.loader.read_yaml import YamlDocument, read_yaml
from horkos.config.loader.sources import Source
from horkos.config.root import CURRENT_VERSION

_ADD = f"Add version: {CURRENT_VERSION} as the first line."
_WRITE = f"Write it as version: {CURRENT_VERSION}, on the first line."
_STOPS = {"version_older", "version_newer"}
"""Problems that stop loading: the rest of a file of another version can't be read by this one."""


@dataclass(frozen=True)
class FileVersion:
    """The version a horkos.yaml is written in, and the version this Horkos reads."""

    file: Path
    """The absolute path of horkos.yaml."""
    shown_as: PurePath
    """The file as problems name it."""
    version: int
    current: int


def version_problems(document: YamlDocument, shown_as: PurePath) -> list[ConfigProblem]:
    """The problem with the file's version, or [] when it's CURRENT_VERSION.

    A missing version or one that isn't a whole number is returned, so loading goes on and
    finds the file's other problems. Raises ConfigLoadError for an older or a newer version:
    nothing more is checked then.
    """
    problem = _version_of(document, shown_as)
    if isinstance(problem, int):
        problem = _compare(problem, document)
    if problem is not None and problem.code in _STOPS:
        raise ConfigLoadError([problem])
    return [] if problem is None else [problem]


def read_version(
    path: str | os.PathLike[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    cwd: str | os.PathLike[str] | None = None,
) -> FileVersion:
    """Find horkos.yaml as load_config does, and read its version, which may be older.

    Raises ConfigLoadError when the file can't be found or read, or when its version is
    missing, isn't a whole number, or is newer than this Horkos reads.
    """
    environ = os.environ if environ is None else environ
    folder = Path.cwd() if cwd is None else Path(cwd).absolute()
    file = find_config(path, environ=environ, cwd=folder)
    shown_as = file.relative_to(folder) if file.is_relative_to(folder) else file
    document = read_yaml(file, shown_as=shown_as)
    version = _version_of(document, shown_as)
    if isinstance(version, ConfigProblem):
        raise ConfigLoadError([version])
    problem = _compare(version, document)
    if problem is not None and problem.code == "version_newer":
        raise ConfigLoadError([problem])
    return FileVersion(file, shown_as, version, CURRENT_VERSION)


def _version_of(document: YamlDocument, shown_as: PurePath) -> int | ConfigProblem:
    """The version as written, or the problem when it's missing or not a whole number."""
    origin = document.origins.get(VERSION_KEY)
    if origin is None:
        place = Source.file(shown_as, 1, 1)
        message = "horkos.yaml has no version."
        return ConfigProblem(VERSION_KEY, place, message, _ADD, "version_missing")
    value = document.data["version"]
    if not isinstance(value, int) or isinstance(value, bool):
        message = f"version is {_written(value, origin.plain)}, but it must be a whole number."
        return ConfigProblem(VERSION_KEY, origin.value, message, _WRITE, "version_not_whole")
    if value < 1:
        message = f"version is {value}, but versions start at 1."
        return ConfigProblem(VERSION_KEY, origin.value, message, _WRITE, "version_below_1")
    return value


def _written(value: object, plain: str | None) -> str:
    """A value that isn't a whole number, as the user wrote it."""
    if isinstance(value, dict):
        return "a section"
    if isinstance(value, list):
        return "a list"
    if plain is not None:
        return plain or "empty"
    return f'"{value}", in quotes' if isinstance(value, str) else str(value)


def _compare(version: int, document: YamlDocument) -> ConfigProblem | None:
    """The problem with a version that isn't this Horkos's, or None."""
    if version == CURRENT_VERSION:
        return None
    place = document.origins[VERSION_KEY].value
    if version < CURRENT_VERSION:
        message = f"horkos.yaml is version {version}; this Horkos reads version {CURRENT_VERSION}."
        fix = "Run horkos config migrate to update it."
        return ConfigProblem(VERSION_KEY, place, message, fix, "version_older")
    message = f"horkos.yaml is version {version}, from a newer Horkos."
    return ConfigProblem(VERSION_KEY, place, message, "Update Horkos.", "version_newer")
