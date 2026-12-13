"""ConfigProblem, one thing wrong with the config, and ConfigLoadError, which holds them all."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import PurePath

from horkos.config.loader.sources import KeyPath, Source

_KIND_ORDER = {"file": 0, "environment": 1, "flag": 2, "default": 3}


def join_words(words: list[str], last: str = "and") -> str:
    """a, b and c, or with last="or", a, b or c."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


@dataclass(frozen=True)
class ConfigProblem:
    """One thing wrong with the config, worded for the person who has to fix it.

    str() reads like a compiler error, with the place first:
    `horkos.yaml:12:9: agents[1].id: Agent id room is reserved: ... Choose another id.`
    For a value from the environment or a flag, the variable or flag takes the file's place.
    """

    key: KeyPath | None
    """The key path at fault, or None when the problem isn't about one key."""
    source: Source | None
    """Where the bad value or key was set, or None when nothing was read yet."""
    message: str
    """What's wrong, in one or two sentences."""
    fix: str | None
    """What to do about it, when the message doesn't already say."""
    code: str
    """A stable name for the kind of problem: Pydantic's error type, or the loader's own."""

    def __str__(self) -> str:
        where = [str(self.source)] if self.source is not None else []
        if self.key is not None and self.key.parts:
            where.append(str(self.key))
        text = " ".join(part for part in (self.message, self.fix) if part)
        return ": ".join([*where, text])


def _file_order(
    problems: Iterable[ConfigProblem],
) -> Callable[[ConfigProblem], tuple[int, int, int, int, str]]:
    """The sort key for file order: each file's problems together, the files in the order they
    first appear in `problems`, such as horkos.yaml and then the fake engine's script."""
    files: dict[PurePath | None, int] = {}
    for problem in problems:
        if problem.source is not None:
            files.setdefault(problem.source.path, len(files))

    def key(problem: ConfigProblem) -> tuple[int, int, int, int, str]:
        source = problem.source
        if source is None:
            return (-1, 0, 0, 0, "")
        kind = _KIND_ORDER[source.kind]
        return (kind, files[source.path], source.line, source.column, source.name)

    return key


class ConfigLoadError(Exception):
    """The config couldn't be loaded. It holds every problem found, in file order.

    Problems with no place come first, then each file's by line and column, a file at a time,
    then the environment's and the flags'. Commands return ExitCode.CONFIG for it.
    """

    def __init__(self, problems: Iterable[ConfigProblem]) -> None:
        problems = list(problems)
        self.problems = tuple(sorted(problems, key=_file_order(problems)))
        super().__init__(str(self))

    def __str__(self) -> str:
        return "\n".join(str(problem) for problem in self.problems)

    @property
    def code(self) -> str:
        """The catalogue code of the first problem: config.<its code, hyphenated>."""
        from horkos.errors import config_code  # horkos.errors imports nothing from the config.

        return config_code(self.problems[0].code if self.problems else "")
