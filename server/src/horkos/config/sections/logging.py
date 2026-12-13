"""The logging section: how much Horkos logs, where, and how long the files are kept.

The logs answer "what happened, and why?" after the fact, so the defaults keep two weeks of them
at a modest size. Levels can be raised for one area at a time, to debug one part without noise.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, Strict, StrictBool, model_validator
from pydantic.config import JsonDict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel

LevelName = Literal["debug", "info", "warning", "error", "critical"]
"""One of the five levels, each with one meaning: see docs/guides/logs.md."""

AREA_SHAPE = re.compile(r"horkos(?:\.[a-z][a-z0-9_]*)+|aiohttp")
"""An area: a logger under horkos., such as horkos.engines, or aiohttp."""


def _check_area(value: str) -> str:
    if AREA_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "log_area",
            "{value} isn't an area Horkos logs under. Name one that starts with horkos., such "
            "as horkos.engines, or aiohttp.",
            {"value": value},
        )
    return value


Area = Annotated[str, AfterValidator(_check_area)]
"""The name of a logger: horkos.<area>, or aiohttp."""
AREA_NAMES: JsonDict = {
    "pattern": f"^(?:{AREA_SHAPE.pattern})$",
    "patternErrorMessage": "An area under horkos., such as horkos.engines, or aiohttp.",
}

MegaBytes = Annotated[float, Strict(), Field(gt=0, le=1024, allow_inf_nan=False)]
"""A size in megabytes (MiB), more than 0 and up to 1024. Fractions are allowed."""

Days = Annotated[int, Strict(), Field(ge=1, le=3650)]
"""A whole number of days, from 1 to 3650 (about ten years)."""


class LoggingSection(ConfigModel):
    """How much Horkos logs, and how long it keeps the log files in the state folder's logs
    folder. HORKOS_LOG_LEVEL and --log-level override level and console_level."""

    level: LevelName = Field(default="info", examples=["info", "debug"])
    """The lowest level written to the log files: debug, info, warning, error or critical."""

    console_level: LevelName = Field(default="info", examples=["warning"])
    """The lowest level horkos serve prints on standard error. The files keep their own level."""

    levels: dict[Area, LevelName] = Field(
        default_factory=dict[str, LevelName],
        examples=[{"horkos.engines": "debug"}],
        json_schema_extra={"propertyNames": AREA_NAMES},
    )
    """A level for one area, written to the files, to debug one part without the noise of the
    rest, such as horkos.engines: debug. An area here takes its level over level."""

    file: StrictBool = Field(default=True, examples=[False])
    """Whether Horkos writes log files at all. Turn it off in a container that collects standard
    error instead."""

    max_file_mb: MegaBytes = Field(default=10, examples=[10])
    """How large one log file grows, in MiB, before Horkos starts the next."""

    max_total_mb: MegaBytes = Field(default=100, examples=[100])
    """How large the logs folder grows, in MiB, before Horkos deletes the oldest files. At least
    max_file_mb."""

    keep_days: Days = Field(default=14, examples=[14])
    """How many days a log file is kept after its last record, from 1 to 3650."""

    @model_validator(mode="after")
    def _total_holds_a_file(self) -> Self:
        if self.max_total_mb < self.max_file_mb:
            raise PydanticCustomError(
                "log_total_below_file",
                "max_total_mb is {total}, below max_file_mb, {file}. Make it at least as large.",
                {
                    "total": self.max_total_mb,
                    "file": self.max_file_mb,
                    "key_path": "logging.max_total_mb",
                },
            )
        return self
