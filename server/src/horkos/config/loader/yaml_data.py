"""Turns the YAML parser's events into plain data, with an origin for every key path.

Building from events, not from ruamel.yaml's nodes or objects, keeps every rule here: each
explicit tag is seen and refused, duplicate keys are caught with both lines, an alias keeps
the place where it's used, and nothing but dicts, lists and core-schema scalars is made.

An alias shares its anchor's value rather than copying it, so the data must be treated as
read-only: the layers copy a mapping before they change it.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.events import (
    AliasEvent,
    CollectionEndEvent,
    CollectionStartEvent,
    DocumentStartEvent,
    MappingStartEvent,
    ScalarEvent,
)

from horkos.config.loader.core_schema import Scalar, resolve_plain
from horkos.config.loader.errors import ConfigProblem
from horkos.config.loader.sources import KeyPath, Origin, Part, Source

type Plain = Scalar | list[Plain] | dict[str, Plain]
"""Data as horkos.yaml holds it: mappings with text keys, lists, and core-schema scalars."""

MAX_NODES = 100_000
"""The most values a file may hold once every alias is counted as a copy of its anchor's
value. It stops a few lines of nested aliases from growing into billions of values."""

MAX_DEPTH = 100
"""The deepest nesting of mappings and lists a file may hold."""

_TOO_MANY = f"This file holds more than {MAX_NODES:,} values once its aliases are repeated."
_TOO_DEEP = f"Values here are nested more than {MAX_DEPTH} levels deep."


@dataclass
class _Open:
    """A mapping or list whose items are still being read."""

    path: KeyPath
    value: dict[str, Plain] | list[Plain]
    anchor: str | None
    first_entry: int
    count_before: int
    key_lines: dict[str, int] = field(default_factory=dict[str, int])
    waiting_key: tuple[str, Source] | None = None


@dataclass(frozen=True)
class _Anchor:
    value: Plain
    entries: list[tuple[tuple[Part, ...], Origin]]
    """The anchored value's own origin first, then every key path below it, relative to it."""
    count: int


def parse_events(text: str) -> Iterator[Any]:
    """ruamel.yaml's parser events for `text`. Only its scanner and parser run: they build no
    values and resolve no tags. The pure-Python parser follows YAML 1.2 more closely than the
    C one."""
    parser: Any = YAML(typ="safe", pure=True)
    return parser.parse(text)


class _StopError(Exception):
    """Reading can't go on: the problem it holds makes the rest of the file meaningless."""


@dataclass
class Built:
    """What the events made: the top value, an origin per key path, and the problems found."""

    root: Plain = None
    origins: dict[KeyPath, Origin] = field(default_factory=dict[KeyPath, Origin])
    problems: list[ConfigProblem] = field(default_factory=list[ConfigProblem])


class _Builder:
    def __init__(self, text: str, file: PurePath, subject: str) -> None:
        self.text = text
        self.file = file
        self.subject = subject
        self.open: list[_Open] = []
        self.entries: list[tuple[KeyPath, Origin]] = []
        self.anchors: dict[str, _Anchor] = {}
        self.count = 0
        self.documents = 0
        self.built = Built()

    def source(self, event: Any) -> Source:
        return Source.file(self.file, event.start_mark.line + 1, event.start_mark.column + 1)

    def problem(
        self, event: Any, code: str, message: str, fix: str, key: KeyPath | None = None
    ) -> ConfigProblem:
        return ConfigProblem(key, self.source(event), message, fix, code)

    def feed(self, event: Any) -> None:
        if isinstance(event, DocumentStartEvent):
            self.documents += 1
            if self.documents > 1:
                fix = "Keep the first: remove this --- line and everything after it."
                message = f"{self.subject} holds more than one YAML document."
                raise _StopError(self.problem(event, "yaml_documents", message, fix))
        if getattr(event, "tag", None) is not None:
            self.built.problems.append(self.tag_problem(event))
        if isinstance(event, ScalarEvent):
            self.scalar(event)
        elif isinstance(event, CollectionStartEvent):
            self.start(event)
        elif isinstance(event, CollectionEndEvent):
            self.end()
        elif isinstance(event, AliasEvent):
            self.alias(event)

    def tag_problem(self, event: Any) -> ConfigProblem:
        words = self.text[event.start_mark.index :].split(maxsplit=2)[:2]
        written = [word.rstrip(",]}") for word in words if word.startswith("!")]
        tag = written[0] if written else str(event.tag)
        message = (
            f"{tag} is a YAML tag, and {self.subject} can't use tags: it holds plain data only."
        )
        fix = f"Remove {tag}. To keep a value as text, put it in quotes."
        return self.problem(event, "yaml_tag", message, fix)

    def slot(self, event: Any) -> tuple[KeyPath, Source] | None:
        """Where a new value goes, and where its key is. None when it's a mapping's key."""
        if not self.open:
            return KeyPath(), Source.file(self.file, 1, 1)
        parent = self.open[-1]
        if isinstance(parent.value, list):
            return parent.path.child(len(parent.value)), self.source(event)
        if parent.waiting_key is None:
            return None
        name, key_source = parent.waiting_key
        return parent.path.child(name), key_source

    def value_slot(self, event: Any) -> tuple[KeyPath, Source]:
        """The slot of a mapping, list or alias, which can't be a key here."""
        slot = self.slot(event)
        if slot is None:
            message = "A key here is a list, a mapping or an alias, not plain text."
            fix = "Write each key as plain text, such as port:."
            raise _StopError(self.problem(event, "yaml_complex_key", message, fix))
        return slot

    def place(self, path: KeyPath, value: Plain, origin: Origin) -> None:
        self.entries.append((path, origin))
        if not self.open:
            self.built.root = value
            return
        parent = self.open[-1]
        if isinstance(parent.value, list):
            parent.value.append(value)
        else:
            parent.value[str(path.parts[-1])] = value
            parent.waiting_key = None

    def add_count(self, count: int, event: Any) -> None:
        self.count += count
        if self.count > MAX_NODES:
            fix = "Use fewer aliases, or write the values out."
            raise _StopError(self.problem(event, "yaml_too_many_values", _TOO_MANY, fix))

    def scalar(self, event: Any) -> None:
        slot = self.slot(event)
        if slot is None:
            self.key(event)
            return
        plain: str | None = None
        value: Scalar = event.value
        if event.style is None:
            plain = event.value
            value = resolve_plain(event.value)
        self.add_count(1, event)
        # The parser places an empty value at the next token, often on the next line: point at
        # its key instead.
        where = slot[1] if plain == "" else self.source(event)
        self.place(slot[0], value, Origin(slot[1], where, plain))
        if event.anchor is not None:
            self.anchors[event.anchor] = _Anchor(value, [((), self.entries[-1][1])], 1)

    def key(self, event: Any) -> None:
        parent = self.open[-1]
        name: str = event.value
        source = self.source(event)
        if event.style is None and name == "<<":
            message = f"<< merge keys are YAML 1.1, and {self.subject} is read as YAML 1.2."
            fix = "Write the keys out, or use an alias for the whole value, such as server: *base."
            self.built.problems.append(self.problem(event, "yaml_merge_key", message, fix))
        elif name in parent.key_lines:
            message = f"This key is set twice, on lines {parent.key_lines[name]} and {source.line}."
            path = parent.path.child(name)
            fix = "Keep one of them."
            self.built.problems.append(
                self.problem(event, "yaml_duplicate_key", message, fix, path)
            )
        else:
            parent.key_lines[name] = source.line
        parent.waiting_key = (name, source)

    def start(self, event: Any) -> None:
        path, key_source = self.value_slot(event)
        if len(self.open) >= MAX_DEPTH:
            fix = f"Flatten it: {self.subject} needs only a few levels."
            raise _StopError(self.problem(event, "yaml_too_deep", _TOO_DEEP, fix, path))
        self.add_count(1, event)
        value: dict[str, Plain] | list[Plain] = {} if isinstance(event, MappingStartEvent) else []
        anchor: str | None = getattr(event, "anchor", None)
        opened = _Open(path, value, anchor, len(self.entries), self.count - 1)
        self.place(path, value, Origin(key_source, self.source(event)))
        self.open.append(opened)

    def end(self) -> None:
        closed = self.open.pop()
        if closed.anchor is not None:
            depth = len(closed.path.parts)
            entries = [(path.parts[depth:], o) for path, o in self.entries[closed.first_entry :]]
            count = self.count - closed.count_before
            self.anchors[closed.anchor] = _Anchor(closed.value, entries, count)

    def alias(self, event: Any) -> None:
        path, key_source = self.value_slot(event)
        anchor = self.anchors.get(event.anchor)
        if anchor is None:
            self.built.problems.append(self.missing_anchor(event, path))
            self.place(path, None, Origin(key_source, self.source(event)))
            return
        self.add_count(anchor.count, event)
        plain = anchor.entries[0][1].plain
        self.place(path, anchor.value, Origin(key_source, self.source(event), plain))
        self.entries.extend((KeyPath(path.parts + rel), o) for rel, o in anchor.entries[1:])

    def missing_anchor(self, event: Any, path: KeyPath) -> ConfigProblem:
        name = event.anchor
        if any(each.anchor == name for each in self.open):
            message = f"The alias *{name} is inside the value that &{name} names, so it never ends."
            return self.problem(event, "yaml_alias_loop", message, "Remove the alias.", path)
        message = f"The alias *{name} names no anchor above it."
        fix = f"Add &{name} to the value it should repeat, above this line."
        return self.problem(event, "yaml_unknown_alias", message, fix, path)


def build(events: Iterable[Any], text: str, file: PurePath, subject: str = "horkos.yaml") -> Built:
    """Build plain data from the events of one YAML stream. `text` is the stream's text and
    `file` the path to show in problems, which call the file `subject`. Parser errors pass
    through: read_yaml words them."""
    builder = _Builder(text, file, subject)
    try:
        for event in events:
            builder.feed(event)
    except _StopError as stop:
        builder.built.problems.append(stop.args[0])
        return builder.built
    builder.built.origins = dict(builder.entries)
    return builder.built
