"""LogSettings: the levels and caps one process logs with, from the flag, the environment and the
config, highest first:

1. `--log-level` on the command;
2. HORKOS_LOG_LEVEL, a tool setting: one level for the files and the console both;
3. the logging section of horkos.yaml, where HORKOS_LOGGING__LEVEL, through the loader's
   environment layer, sets logging.level like any other key;
4. the defaults: info everywhere, files on, 10 MiB a file, 100 MiB in all, 14 days.

So HORKOS_LOG_LEVEL is the quick switch for one run, and wins over logging.level whether the file
or HORKOS_LOGGING__LEVEL set it; logging.levels still raises the areas it names.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import timedelta

from horkos.config import LoggingSection
from horkos.logs.events import LEVELS, Level
from horkos.logs.prune import MB, Caps

VARIABLE = "HORKOS_LOG_LEVEL"


class BadLogLevel(ValueError):  # noqa: N818 (named for what happened)
    """HORKOS_LOG_LEVEL or --log-level names no level."""

    code = "logs.bad-setting"

    def __init__(self, given: str, where: str) -> None:
        self.what = f"{where} is {given!r}, which isn't a log level."
        self.fix = f"set it to one of {', '.join(LEVELS)}, or unset it."
        super().__init__(self.what)


@dataclass(frozen=True, slots=True)
class LogSettings:
    """How one process logs: the files' level, the console's, the areas', and the caps."""

    level: Level = "info"
    """The lowest level written to the files."""
    console_level: Level = "info"
    """The lowest level printed on standard error, by horkos serve."""
    levels: Mapping[str, Level] = field(default_factory=dict[str, Level])
    """Levels for single areas in the files, such as horkos.engines: debug."""
    file: bool = True
    """Whether log files are written."""
    max_file_mb: float = 10
    max_total_mb: float = 100
    keep_days: int = 14

    @property
    def caps(self) -> Caps:
        return Caps(
            int(self.max_file_mb * MB), int(self.max_total_mb * MB), timedelta(days=self.keep_days)
        )

    def described(self) -> dict[str, object]:
        """The levels, for the start-up record: the files', the console's and each area's."""
        return {"file": self.level, "console": self.console_level, "areas": dict(self.levels)}


def checked_level(given: str, where: str) -> Level:
    """`given` as a level, in any case. Raises BadLogLevel naming `where` it came from."""
    level = given.strip().lower()
    if level not in LEVELS:
        raise BadLogLevel(given, where)
    return level


def resolve(
    section: LoggingSection | None,
    *,
    flag: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> LogSettings:
    """The settings for a process, by the precedence in the module docstring. `section` is the
    config's logging section, or None without a config. Raises BadLogLevel."""
    section = section or LoggingSection()
    level: Level = section.level
    console: Level = section.console_level
    override = None
    if flag is not None:
        override = checked_level(flag, "--log-level")
    elif environ and environ.get(VARIABLE):
        override = checked_level(environ[VARIABLE], VARIABLE)
    if override is not None:
        level = console = override
    return LogSettings(
        level, console, dict(section.levels), section.file,
        section.max_file_mb, section.max_total_mb, section.keep_days,
    )  # fmt: skip
