"""LogSettings: --log-level, then HORKOS_LOG_LEVEL, then the logging section, then defaults."""

from datetime import timedelta

import pytest

from horkos.config import LoggingSection
from horkos.logs import BadLogLevel, LogSettings, resolve
from horkos.logs.prune import MB, Caps

SECTION = LoggingSection.model_validate(
    {"level": "warning", "console_level": "error", "levels": {"horkos.engines": "debug"},
     "file": False, "max_file_mb": 2, "max_total_mb": 8, "keep_days": 3}
)  # fmt: skip


def test_the_defaults() -> None:
    found = resolve(None)
    assert found == LogSettings()
    assert (found.level, found.console_level, found.file) == ("info", "info", True)
    assert found.caps == Caps(10 * MB, 100 * MB, timedelta(days=14))


def test_the_section_is_used_as_written() -> None:
    found = resolve(SECTION)
    assert found == LogSettings("warning", "error", {"horkos.engines": "debug"}, False, 2, 8, 3)
    assert found.described() == {
        "file": "warning", "console": "error", "areas": {"horkos.engines": "debug"}
    }  # fmt: skip


def test_the_variable_wins_over_the_section_for_both_levels() -> None:
    found = resolve(SECTION, environ={"HORKOS_LOG_LEVEL": " DEBUG "})
    assert (found.level, found.console_level) == ("debug", "debug")
    assert found.levels == {"horkos.engines": "debug"}  # The areas still apply.


def test_the_flag_wins_over_the_variable() -> None:
    found = resolve(SECTION, flag="critical", environ={"HORKOS_LOG_LEVEL": "debug"})
    assert (found.level, found.console_level) == ("critical", "critical")


def test_an_empty_variable_is_unset() -> None:
    assert resolve(SECTION, environ={"HORKOS_LOG_LEVEL": ""}).level == "warning"


@pytest.mark.parametrize(
    ("flag", "environ", "what"),
    [
        ("loud", {}, "--log-level is 'loud', which isn't a log level."),
        (
            None,
            {"HORKOS_LOG_LEVEL": "verbose"},
            "HORKOS_LOG_LEVEL is 'verbose', which isn't a log level.",
        ),
    ],
)
def test_a_bad_level_names_where_it_came_from(
    flag: str | None, environ: dict[str, str], what: str
) -> None:
    with pytest.raises(BadLogLevel) as raised:
        resolve(None, flag=flag, environ=environ)
    assert (raised.value.what, raised.value.code) == (what, "logs.bad-setting")
    assert (
        raised.value.fix == "set it to one of debug, info, warning, error, critical, or unset it."
    )
