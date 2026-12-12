"""Where a value in the config came from: KeyPath names it, Source says where it was set."""

import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import Literal, Self

type Part = str | int
"""One step in a key path: a key in a mapping, or an index in a list."""

_STEP = re.compile(r"([a-z_][a-z0-9_-]*)((?:\[\d+\])*)")
_INDEX = re.compile(r"\[(\d+)\]")
_PLAIN_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")


@dataclass(frozen=True)
class KeyPath:
    """The path to one key or list item in horkos.yaml, such as server.port, agents[1].role or
    models.presets.careful.model, where careful is a name the user chose.

    The empty path is the top of the file.
    """

    parts: tuple[Part, ...] = ()

    @classmethod
    def parse(cls, text: str) -> Self:
        """Read a path written as str() writes it, such as agents[1].role."""
        parts: list[Part] = []
        for step in text.split(".") if text else []:
            match = _STEP.fullmatch(step)
            if match is None:
                raise ValueError(f"{text!r} isn't a key path, such as server.port or agents[1].id")
            parts.append(match[1])
            parts.extend(int(index) for index in _INDEX.findall(match[2]))
        return cls(tuple(parts))

    def child(self, part: Part) -> Self:
        """This path, one step further down."""
        return type(self)((*self.parts, part))

    @property
    def parent(self) -> Self:
        """The path one step up. The top of the file is its own parent."""
        return type(self)(self.parts[:-1])

    def is_within(self, other: "KeyPath") -> bool:
        """Whether this path is `other` or below it."""
        return self.parts[: len(other.parts)] == other.parts

    def __str__(self) -> str:
        text = ""
        for part in self.parts:
            if isinstance(part, int):
                text += f"[{part}]"
            elif _PLAIN_KEY.fullmatch(part):
                text += f".{part}" if text else part
            else:
                text += f'["{part}"]'
        return text


type SourceKind = Literal["default", "file", "environment", "flag"]


@dataclass(frozen=True)
class Source:
    """Where a value was set: a model default, a place in horkos.yaml, an environment variable
    or a command-line flag. Make one with the class method for its kind."""

    kind: SourceKind
    path: PurePath | None = None
    """The file, for a file source, as the user should see it."""
    line: int = 0
    """The line in the file, from 1, as editors count. 0 for other kinds."""
    column: int = 0
    """The column in the line, from 1, as editors count. 0 for other kinds."""
    name: str = ""
    """The environment variable's or the flag's name. Empty for other kinds."""

    @classmethod
    def default(cls) -> Self:
        return cls("default")

    @classmethod
    def file(cls, path: PurePath, line: int, column: int) -> Self:
        return cls("file", path=path, line=line, column=column)

    @classmethod
    def environment(cls, name: str) -> Self:
        return cls("environment", name=name)

    @classmethod
    def flag(cls, name: str) -> Self:
        return cls("flag", name=name)

    def __str__(self) -> str:
        """horkos.yaml:12:9 for a file, the name for a variable or flag, else default."""
        if self.kind == "file":
            return f"{self.path}:{self.line}:{self.column}"
        return self.name or self.kind


@dataclass(frozen=True)
class Origin:
    """Where one key path was set, as the loader keeps it while it works.

    `key` is where the key is written, or the item itself in a list. `value` is where its value
    starts. `plain` is the value's text when it was written without quotes, so an error can
    say exactly what to quote.
    """

    key: Source
    value: Source
    plain: str | None = None
