"""Reads one YAML file into plain data, with a position for every key and value.

The file must be UTF-8, with or without a byte order mark, and at most MAX_FILE_BYTES long.
CRLF and CR line endings read as LF, so lines and columns match an editor's on every system.
ruamel.yaml only scans and parses: yaml_data builds the values, by YAML 1.2's core schema.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import NoReturn

from ruamel.yaml.error import MarkedYAMLError
from ruamel.yaml.reader import ReaderError

from horkos.config.loader.errors import ConfigLoadError, ConfigProblem, join_words
from horkos.config.loader.keys import required_sections
from horkos.config.loader.sources import KeyPath, Origin, Source
from horkos.config.loader.yaml_data import Plain, build, parse_events
from horkos.config.loader.yaml_errors import character_problem, syntax_problem
from horkos.config.root import CURRENT_VERSION

MAX_FILE_BYTES = 1024 * 1024
"""The largest horkos.yaml the loader reads: 1 MiB. Settings need far less."""

_BYTE_ORDER_MARK = b"\xef\xbb\xbf"
_VERSION_LINE = re.compile(r"^%YAML[ \t]+(\S*)", re.MULTILINE)


@dataclass(frozen=True)
class YamlDocument:
    """A file's top-level mapping as plain data, and where each key path in it is written."""

    data: Mapping[str, Plain]
    origins: Mapping[KeyPath, Origin]


@dataclass(frozen=True)
class YamlValue:
    """A file's top value as plain data, whatever kind it is, and where each key path in it is
    written."""

    root: Plain
    origins: Mapping[KeyPath, Origin]


def read_yaml_value(
    file: Path, *, shown_as: PurePath, subject: str, text: str | None = None
) -> YamlValue:
    """Read `file` into plain data, by horkos.yaml's rules, whatever its top value is. Problems
    name it as `shown_as` and call it `subject`, such as fake.yaml. `text`, when given, is read
    in place of the file's content.

    Raises ConfigLoadError with every tag and duplicate key found, or with the one problem
    that stopped reading: a syntax error, a cap, or a file that can't be read or isn't text.
    """
    if text is None:
        text = _text(file, shown_as, subject)
    else:
        text = _decoded(text.encode("utf-8"), shown_as, subject)
    version = _VERSION_LINE.search(text)
    if version is not None and version[1] != "1.2":
        line = text.count("\n", 0, version.start()) + 1
        message = f"This line asks for YAML {version[1]}, but {subject} is read as YAML 1.2."
        _stop(shown_as, line, 1, "yaml_version", message, "Remove the %YAML line.")
    try:
        built = build(parse_events(text), text, shown_as, subject)
    except MarkedYAMLError as error:
        raise ConfigLoadError([syntax_problem(error, shown_as)]) from None
    except ReaderError as error:
        raise ConfigLoadError([character_problem(error, text, shown_as)]) from None
    if built.problems:
        raise ConfigLoadError(built.problems)
    return YamlValue(built.root, built.origins)


def read_yaml(file: Path, *, shown_as: PurePath, text: str | None = None) -> YamlDocument:
    """Read horkos.yaml into plain data, as read_yaml_value() does, and check its top value is
    a mapping of sections. Problems name it as `shown_as`."""
    value = read_yaml_value(file, shown_as=shown_as, subject="horkos.yaml", text=text)
    if value.root is None:
        sections = join_words(required_sections())
        fix = f"Add version: {CURRENT_VERSION} and the sections it needs: {sections}."
        _stop(shown_as, 1, 1, "empty_file", "horkos.yaml is empty.", fix)
    if not isinstance(value.root, dict):
        kind = "a list" if isinstance(value.root, list) else "a single value"
        root = value.origins[KeyPath()].value
        message = f"The top of horkos.yaml must be a mapping of sections, but it's {kind}."
        fix = "Start each section at the left edge, as name: value, such as project:."
        _stop(shown_as, root.line, root.column, "not_a_mapping", message, fix)
    return YamlDocument(value.root, value.origins)


def read_value(text: str) -> Plain:
    """One value written as YAML, such as 8800, true or "8800", read by the same rules as
    horkos.yaml: YAML 1.2's core schema and no tags. Raises ValueError, saying why, for text
    that isn't one YAML value."""
    shown = PurePath("value")
    try:
        built = build(parse_events(text), text, shown)
    except MarkedYAMLError as error:
        problem = syntax_problem(error, shown)
        raise ValueError(f"{problem.message} {problem.fix or ''}".strip()) from None
    except ReaderError as error:
        raise ValueError(character_problem(error, text, shown).message) from None
    if built.problems:
        raise ValueError(built.problems[0].message)
    return built.root


def _text(file: Path, shown_as: PurePath, subject: str) -> str:
    try:
        with file.open("rb") as stream:
            raw = stream.read(MAX_FILE_BYTES + 1)
    except OSError as error:
        problem = f"{shown_as} can't be read: {error.strerror or error}."
        fix = "Check that the file exists and that you can read it."
        raise ConfigLoadError(
            [ConfigProblem(None, None, problem, fix, "file_unreadable")]
        ) from None
    return _decoded(raw, shown_as, subject)


def _decoded(raw: bytes, shown_as: PurePath, subject: str) -> str:
    """The file's bytes as text, with LF line endings and no byte order mark."""
    if len(raw) > MAX_FILE_BYTES:
        message = f"{shown_as} is larger than 1 MiB, the most {subject} can be."
        fix = "Keep only settings in it, and put long text, such as role prompts, in role files."
        if subject != "horkos.yaml":
            fix = "Split it, or make it shorter."
        raise ConfigLoadError([ConfigProblem(None, None, message, fix, "file_too_large")])
    raw = raw.removeprefix(_BYTE_ORDER_MARK)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        before = raw[: error.start]
        line = before.count(b"\n") + 1
        column = len(before[before.rfind(b"\n") + 1 :].decode("utf-8", "replace")) + 1
        _stop(shown_as, line, column, "not_utf8", "This line isn't UTF-8 text.", "Save as UTF-8.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _stop(file: PurePath, line: int, column: int, code: str, message: str, fix: str) -> NoReturn:
    problem = ConfigProblem(None, Source.file(file, line, column), message, fix, code)
    raise ConfigLoadError([problem])
