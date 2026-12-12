"""The private term list: where it is, what it holds, and how its entries match text.

The list lives only on a maintainer's machine, never in the repository, because the list itself
would leak what it protects. Nothing here ever puts the list's path or any entry in a message:
errors name the source that set the list and the line number, and matches are masked.

The list is plain UTF-8, one entry per line. Blank lines and lines starting with `#` are skipped.
A plain entry matches as a whole word, ignoring case. An entry starting `re:` is a Python regular
expression, also matched ignoring case. Where the list is set is read from `.horkos/terms.toml`.
"""

import re
import sys
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from horkos.checks.files import CheckError, ConfigError, UsageError, run_git, without_bom

TERMS_CONFIG = Path(".horkos/terms.toml")
REGEX_PREFIX = "re:"
COMMENT_PREFIX = "#"
# A match shows only its first character, then a fixed run of asterisks, so a log holds neither
# the term nor its length.
MASK = "****"

LIST_FIX = "correct that line of the private term list, then run the check again."
LIST_SOURCES = "--list, the {variable} environment variable or git config {key}"


@dataclass(frozen=True, slots=True)
class TermsConfig:
    """The names under which a maintainer sets the list's path, from `.horkos/terms.toml`."""

    environment_variable: str
    git_config_key: str


# Used only when a repository has no .horkos/terms.toml, such as when the check runs elsewhere.
DEFAULT_CONFIG = TermsConfig("HORKOS_PRIVATE_TERMS", "horkos.privateTerms")


def load_config(root: Path | None) -> TermsConfig:
    """Read `.horkos/terms.toml` under `root`, or the defaults when there is none."""
    path = root / TERMS_CONFIG if root is not None else None
    if path is None or not path.is_file():
        return DEFAULT_CONFIG
    name = TERMS_CONFIG.as_posix()
    fix = f"correct {name}, then run the check again."
    try:
        data = tomllib.loads(without_bom(path.read_bytes()).decode())
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{name} is not valid TOML: {error}", fix) from error
    table: object = data.get("list")
    values = cast("dict[str, object]", table) if isinstance(table, dict) else {}
    variable, key = values.get("environment-variable"), values.get("git-config-key")
    if not isinstance(variable, str) or not variable or not isinstance(key, str) or not key:
        raise ConfigError(
            f"{name} needs a [list] table with environment-variable and git-config-key", fix
        )
    return TermsConfig(variable, key)


@dataclass(frozen=True, slots=True)
class ListSource:
    """Where the list is: its path, and the name of the setting that gave it, for messages."""

    path: Path
    setting: str


def expand_home(value: str, home: Path | None = None, platform: str = sys.platform) -> Path:
    """`value` as a path, with a leading `~` turned into the user's home folder.

    One rule for --list, the environment variable and git config alike: `~` on its own, or
    followed by `/` (or `\\` on Windows), is the home folder the system reports, from
    `Path.home()`: USERPROFILE on Windows, HOME elsewhere. Git's own `--type=path` expands `~`
    from HOME, which Git Bash sets to another folder than USERPROFILE, so git config is read
    raw and expanded here too. `~user` and a `~` anywhere else are left as they are.
    """
    separators = ("/", "\\") if platform == "win32" else ("/",)
    if value == "~" or value.startswith(tuple(f"~{sep}" for sep in separators)):
        return (home or Path.home()) / value[2:]
    return Path(value)


def _git_config(cwd: Path, key: str) -> str | None:
    # Read raw: `~` is expanded by expand_home, like the other settings. git config exits 1
    # when the key is not set.
    try:
        output = run_git(cwd, "config", "--get", key)
    except CheckError:
        return None
    return output.decode(errors="surrogateescape").strip() or None


def find_list(
    given: str | None, environ: Mapping[str, str], config: TermsConfig, cwd: Path
) -> ListSource | None:
    """Return the list the first setting points at: `--list`, the variable, then git config."""
    if given:
        return ListSource(expand_home(given), "--list")
    variable = environ.get(config.environment_variable, "")
    if variable:
        path = expand_home(variable)
        return ListSource(path, f"the {config.environment_variable} environment variable")
    configured = _git_config(cwd, config.git_config_key)
    if configured:
        return ListSource(expand_home(configured), f"git config {config.git_config_key}")
    return None


@dataclass(frozen=True, slots=True)
class Term:
    """One entry of the list, compiled. `line` is its line number in the list."""

    line: int
    pattern: re.Pattern[str]


def _plain(entry: str) -> str:
    # A whole word: no letter, digit or underscore just before or after it. Unlike \b, this also
    # holds for an entry that starts or ends with a dot, slash or hyphen.
    return rf"(?<!\w){re.escape(entry)}(?!\w)"


def parse_list(data: bytes) -> list[Term]:
    """Compile every entry in the list's bytes. Raise `ConfigError` naming the line, never it."""
    terms: list[Term] = []
    for number, raw in enumerate(without_bom(data).splitlines(), start=1):
        try:
            line = raw.decode().strip()
        except UnicodeDecodeError as error:
            message = f"line {number} of the private term list is not valid UTF-8"
            raise ConfigError(message, LIST_FIX) from error
        if not line or line.startswith(COMMENT_PREFIX):
            continue
        source = line.removeprefix(REGEX_PREFIX) if line.startswith(REGEX_PREFIX) else None
        if source is not None and not source:
            message = f"line {number} of the private term list has an empty regular expression"
            raise ConfigError(message, LIST_FIX)
        try:
            pattern = re.compile(_plain(line) if source is None else source, re.IGNORECASE)
        except re.error as error:
            # Only the line and the position: re's own messages can quote part of the pattern,
            # such as a group name or an escape, so they are never shown.
            where = f" (error at character {error.pos + 1})" if error.pos is not None else ""
            message = (
                f"line {number} of the private term list is not a valid regular expression{where}"
            )
            raise ConfigError(message, LIST_FIX) from error
        terms.append(Term(number, pattern))
    if not terms:
        raise ConfigError(
            "the private term list has no entries",
            "add at least one entry, or unset the list to skip the check.",
        )
    return terms


def load_list(source: ListSource, config: TermsConfig) -> list[Term]:
    """Read and compile the list. A path that is set but can't be read is a usage error."""
    where = LIST_SOURCES.format(variable=config.environment_variable, key=config.git_config_key)
    try:
        data = source.path.read_bytes()
    except OSError as error:
        raise UsageError(
            f"the private term list set by {source.setting} doesn't exist or can't be read",
            f"point {where} at a readable file, or unset it to skip the check.",
        ) from error
    return parse_list(data)


def mask(text: str) -> str:
    """Show only the first character of a match: `acme-internal` becomes `a****`."""
    return text[:1] + MASK


@dataclass(frozen=True, slots=True)
class Match:
    """A masked match in one text: where it starts, 1-based, and the list line it matched."""

    line: int
    column: int
    masked: str
    entry_line: int


def find_matches(text: str, terms: Sequence[Term]) -> list[Match]:
    """Every match of every term in `text`, sorted by position. Empty matches are skipped."""
    # Two entries that match at the same place are one match there, credited to the first entry.
    found: dict[int, Match] = {}
    for term in terms:
        for start, matched in _matches(text, term.pattern):
            if start not in found:
                line = text.count("\n", 0, start) + 1
                column = start - (text.rfind("\n", 0, start) + 1) + 1
                found[start] = Match(line, column, mask(matched), term.line)
    return [found[start] for start in sorted(found)]


def _matches(text: str, pattern: re.Pattern[str]) -> Iterator[tuple[int, str]]:
    for match in pattern.finditer(text):
        if match.group():
            yield match.start(), match.group()


def redact(text: str, terms: Sequence[Term]) -> str:
    """Mask every match inside `text`, such as a file or branch name shown beside a match."""
    spans = sorted(
        (start, start + len(matched))
        for term in terms
        for start, matched in _matches(text, term.pattern)
    )
    parts: list[str] = []
    done = 0
    for start, end in spans:
        if start >= done:
            parts += [text[done:start], mask(text[start:end])]
        done = max(done, end)
    return "".join([*parts, text[done:]])
