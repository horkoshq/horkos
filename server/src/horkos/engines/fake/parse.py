"""parse_script(): a FakeScript from plain data, as YAML or JSON load it.

Every problem found is kept, each naming its key path, such as rules[2].then[0].say, saying
what's wrong and what's allowed. The config layer reads the YAML and maps each path to its file,
line and column; this module reads no file. In YAML, the grammar is:

    rules:
      - when: {agent: reviewer, text_contains: review, text_matches: "^go", turn: 1}
        then:
          - say: "Looking at {input}"
            chunk: word                 # or line, or whole
          - call: lookup
            arguments: {query: "{input}"}
          - wait: 2
          - notify: "The review is slow today."
            level: warning              # or info, the default
          - fail: rate_limited
            message: "Too many requests."
          - silent
          - work_until_interrupted      # or {work_until_interrupted: "Thinking"}
        times: 1
    default:
      - say: "Hello."
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from horkos.engines.errors import ERROR_KINDS, ErrorKind
from horkos.engines.events import NOTICE_LEVELS, NoticeLevel
from horkos.engines.fake.actions import (
    CHUNKINGS,
    Action,
    CallTool,
    Chunking,
    Fail,
    Notify,
    Say,
    Silent,
    Wait,
    WorkUntilInterrupted,
)
from horkos.engines.fake.script import FakeScript, Match, Rule
from horkos.json_data import JsonData

type Path = tuple[str | int, ...]
"""A key path, such as ("rules", 2, "then", 0)."""

ACTION_KEYS = {
    "say": ("chunk",),
    "call": ("arguments",),
    "wait": (),
    "notify": ("level",),
    "fail": ("message", "retryable", "retry_after"),
    "work_until_interrupted": (),
}
"""Each action written as a mapping, with the keys it takes beside its own."""
WORDS = {"silent": Silent, "work_until_interrupted": WorkUntilInterrupted}
"""The actions written as one word."""
ACTION_NAMES = "say, call, wait, notify, fail, silent or work_until_interrupted"


def render(path: Path) -> str:
    """`path` as a script author reads it, such as rules[2].then[0].say."""
    text = ""
    for part in path:
        text += f"[{part}]" if isinstance(part, int) else f".{part}" if text else part
    return text or "script"


@dataclass(frozen=True, slots=True)
class ScriptProblem:
    """One thing wrong with a script: where it is, and what's wrong."""

    path: Path
    """The key path at fault, such as ("rules", 2, "then", 0). Empty for the whole script."""
    message: str
    """What's wrong and what's allowed, in a sentence or two."""

    def __str__(self) -> str:
        return f"{render(self.path)}: {self.message}"


class ScriptError(ValueError):
    """The data isn't a valid script. `problems` holds every problem found, in order."""

    def __init__(self, problems: list[ScriptProblem]) -> None:
        self.problems = tuple(problems)
        """Every problem, in the order the data holds them."""
        super().__init__("\n".join(map(str, self.problems)))


def parse_script(data: object) -> FakeScript:
    """The FakeScript that `data` describes. Raises ScriptError with every problem in it."""
    parser = _Parser()
    script = parser.script(data)
    if script is None:
        raise ScriptError(parser.problems)
    return script


def _kind(value: object) -> str:
    """What `value` is, in words: text, a number, a list."""
    if value is None:
        return "nothing"
    if isinstance(value, bool):
        return "true or false"
    names: dict[type, str] = {
        str: "text",
        int: "a number",
        float: "a number",
        list: "a list",
        dict: "a mapping",
    }
    return names.get(type(value), type(value).__name__)


class _KeyedError(ValueError):
    """A problem with `key`, one of the keys beside an action's own."""

    def __init__(self, key: str, message: str) -> None:
        super().__init__(message)
        self.key = key


def _one_of[T](value: object, allowed: tuple[T, ...], key: str) -> T:
    """The item of `allowed` equal to `value`, or a problem with `key` that lists them."""
    for each in allowed:
        if each == value:
            return each
    listed = ", ".join(map(str, allowed))
    raise _KeyedError(key, f"{key} must be one of {listed}, not {value!r}.")


def _is_agents(value: object) -> bool:
    """Whether `value` is an agent's id, or a list of them, as when.agent takes."""
    items = cast(list[object], value) if isinstance(value, list) else [value]
    return all(isinstance(item, str) for item in items)


def _agents(value: object) -> str | tuple[str, ...] | None:
    """when.agent as Match takes it: a list becomes a tuple."""
    if isinstance(value, list):
        return tuple(cast(list[str], value))
    return cast(str | None, value)


MATCH_FIELDS: dict[str, tuple[str, Callable[[object], bool]]] = {
    "agent": ("an agent's id or a list of them", _is_agents),
    "text_contains": ("text", lambda value: isinstance(value, str)),
    "text_matches": ("a regular expression, as text", lambda value: isinstance(value, str)),
    "turn": ("a whole number from 1", lambda value: type(value) is int),
}
"""Each key of when, what it takes in words, and whether a value fits."""


def _regex_error(pattern: str) -> str | None:
    """Why `pattern` isn't a regular expression, or None when it is one."""
    try:
        re.compile(pattern)
    except re.error as error:
        return str(error)
    return None


def _text(value: object, key: str) -> str:
    if not isinstance(value, str):
        raise _KeyedError(key, f"{key} takes text, not {_kind(value)}.")
    return value


def _seconds(value: object, key: str) -> float:
    if type(value) not in (int, float):
        raise _KeyedError(key, f"{key} takes a number of seconds, not {_kind(value)}.")
    return cast(float, value)


class _Parser:
    def __init__(self) -> None:
        self.problems: list[ScriptProblem] = []

    def problem(self, path: Path, message: str) -> None:
        self.problems.append(ScriptProblem(path, message))

    def made[T](self, path: Path, make: Callable[[], T]) -> T | None:
        """make(), or None after a problem with the error it raised, at `path` or its key."""
        try:
            return make()
        except _KeyedError as error:
            self.problem((*path[:-1], error.key) if path else (error.key,), str(error))
        except (ValueError, TypeError) as error:
            self.problem(path, str(error))
        return None

    def mapping(
        self, value: object, path: Path, keys: tuple[str, ...], what: str
    ) -> dict[str, object] | None:
        """`value`, `what` in a sentence, as a mapping whose keys are all in `keys`, or None
        after the problems."""
        if not isinstance(value, dict):
            self.problem(
                path, f"{what} must be a mapping of {', '.join(keys)}, not {_kind(value)}."
            )
            return None
        found = cast(dict[str, object], value)
        unknown = [key for key in found if key not in keys]
        for key in unknown:
            self.problem((*path, key), f"{key} isn't a key here: use {', '.join(keys)}.")
        return None if unknown else found

    def script(self, data: object) -> FakeScript | None:
        if data is None:
            self.problem((), "The script is empty: give it rules, a default, or both.")
            return None
        found = self.mapping(data, (), ("rules", "default"), "A script")
        if found is None:
            return None
        rules: list[Rule | None] = []
        listed = found.get("rules", [])
        if isinstance(listed, list):
            items = cast(list[object], listed)
            rules = [self.rule(item, ("rules", index)) for index, item in enumerate(items)]
        else:
            self.problem(("rules",), f"rules must be a list of rules, not {_kind(listed)}.")
        default = self.actions(found["default"], ("default",)) if "default" in found else ()
        if self.problems or default is None:
            return None
        made = tuple(rule for rule in rules if rule is not None)
        return FakeScript(rules=made, default=default) if default else FakeScript(rules=made)

    def rule(self, value: object, path: Path) -> Rule | None:
        found = self.mapping(value, path, ("when", "then", "times"), "A rule")
        if found is None:
            return None
        when = self.match(found.get("when", {}), (*path, "when"))
        then = self.actions(found.get("then"), (*path, "then"))
        times = found.get("times")
        if times is not None and (type(times) is not int or times < 1):
            self.problem(
                (*path, "times"), f"times must be a whole number, 1 or more, not {times!r}."
            )
            return None
        if when is None or then is None:
            return None
        return Rule(when=when, then=then, times=times)

    def match(self, value: object, path: Path) -> Match | None:
        found = self.mapping(value, path, tuple(MATCH_FIELDS), "when")
        if found is None:
            return None
        bad = [
            (key, f"{key} must be {wanted}, not {_kind(found[key])}.")
            for key, (wanted, fits) in MATCH_FIELDS.items()
            if found.get(key) is not None and not fits(found[key])
        ]
        turn, pattern = found.get("turn"), found.get("text_matches")
        if type(turn) is int and turn < 1:
            bad.append(("turn", f"turn counts from 1, not {turn}."))
        if isinstance(pattern, str) and (error := _regex_error(pattern)):
            bad.append(("text_matches", f"text_matches isn't a regular expression: {error}."))
        for key, message in bad:
            self.problem((*path, key), message)
        if bad:
            return None
        return self.made(
            path,
            lambda: Match(
                agent=_agents(found.get("agent")),
                text_contains=cast(str | None, found.get("text_contains")),
                text_matches=cast(str | None, found.get("text_matches")),
                turn=cast(int | None, found.get("turn")),
            ),
        )

    def actions(self, value: object, path: Path) -> tuple[Action, ...] | None:
        if not isinstance(value, list) or not value:
            what = "an empty list" if isinstance(value, list) else _kind(value)
            self.problem(path, f"Give a list of one or more actions here, not {what}.")
            return None
        items = cast(list[object], value)
        made = [self.action(item, (*path, index)) for index, item in enumerate(items)]
        actions = tuple(action for action in made if action is not None)
        return actions if len(actions) == len(made) else None

    def action(self, value: object, path: Path) -> Action | None:
        if isinstance(value, str):
            if value in WORDS:
                return WORDS[value]()
            self.problem(path, f"{value} isn't an action: use {ACTION_NAMES}.")
            return None
        if not isinstance(value, dict):
            message = f"An action is one word, or a mapping such as say: Hello, not {_kind(value)}."
            self.problem(path, message)
            return None
        keys = cast(dict[str, object], value)
        named = [key for key in keys if key in ACTION_KEYS]
        if not named:
            listed = " or ".join(keys) or "nothing"
            self.problem(path, f"{listed} isn't an action: use {ACTION_NAMES}.")
            return None
        if len(named) > 1:
            listed = " and ".join(named)
            self.problem(path, f"An action does one thing, but this one names {listed}.")
            return None
        name = named[0]
        found = self.mapping(keys, path, (name, *ACTION_KEYS[name]), "An action")
        if found is None:
            return None
        return self.made((*path, name), lambda: _build(name, found))


def _build(name: str, found: dict[str, object]) -> Action:
    """The action `name` from its keys. Each action's own checks refuse what's left."""
    value = found[name]
    if name == "say":
        chunk: Chunking = _one_of(found.get("chunk", "word"), CHUNKINGS, "chunk")
        return Say(_text(value, "say"), chunk=chunk)
    if name == "call":
        arguments = found.get("arguments", {})
        if not isinstance(arguments, dict):
            raise _KeyedError("arguments", f"arguments must be a mapping, not {_kind(arguments)}.")
        return CallTool(_text(value, "call"), cast(dict[str, JsonData], arguments))
    if name == "wait":
        return Wait(_seconds(value, "wait"))
    if name == "notify":
        level: NoticeLevel = _one_of(found.get("level", "info"), NOTICE_LEVELS, "level")
        return Notify(level, _text(value, "notify"))
    if name == "fail":
        return _fail(value, found)
    return WorkUntilInterrupted(_text(value, "work_until_interrupted"))


def _fail(value: object, found: dict[str, object]) -> Fail:
    kind: ErrorKind = _one_of(value, ERROR_KINDS, "fail")
    if "message" not in found:
        raise ValueError("fail needs a message beside it, for the operator.")
    retryable = found.get("retryable")
    if retryable is not None and not isinstance(retryable, bool):
        raise _KeyedError("retryable", f"retryable must be true or false, not {_kind(retryable)}.")
    retry_after = found.get("retry_after")
    return Fail(
        kind,
        _text(found["message"], "message"),
        retryable=retryable,
        retry_after=None if retry_after is None else _seconds(retry_after, "retry_after"),
    )
