"""The conformance cases for the logging section: each key's valid values and each rule broken.

CASES in cases.py takes these in place, so the corpus stays one list."""

from tests.config.schema.case_kit import Case, bad, ok, setting


def logs(key: str, value: object) -> Case:
    """A valid case that sets logging.<key> to `value`."""
    return ok(f"logging {key} {value!r}", f"logging.{key}", setting(f"logging.{key}", value))


def refused(key: str, value: object, **extra: str) -> Case:
    """An invalid case that sets logging.<key> to `value`."""
    data = setting(f"logging.{key}", value)
    return bad(f"logging {key} {value!r} refused", f"logging.{key}", data, **extra)


LOGGING_CASES: list[Case] = [
    ok("logging empty", "logging", setting("logging", {})),
    bad("logging is a list", "logging", setting("logging", ["info"])),
    bad("unknown logging key", "logging", setting("logging.format", "json")),
    logs("level", "debug"),
    logs("level", "critical"),
    refused("level", "verbose"),
    refused("level", "INFO"),
    logs("console_level", "warning"),
    refused("console_level", 20),
    logs("levels", {"horkos.engines": "debug", "aiohttp": "warning"}),
    logs("levels", {}),
    refused("levels", {"engines": "debug"}),
    refused("levels", {"horkos": "debug"}),
    refused("levels", {"horkos.engines": "loud"}),
    logs("file", False),
    refused("file", "no"),
    logs("max_file_mb", 0.5),
    ok(
        "logging max_file_mb 1024, the most, with a total as large",
        "logging.max_file_mb",
        setting("logging", {"max_file_mb": 1024, "max_total_mb": 1024}),
    ),
    refused("max_file_mb", 0),
    refused("max_file_mb", 2048),
    refused("max_file_mb", "10"),
    logs("max_total_mb", 1024),
    refused("max_total_mb", -1),
    logs("keep_days", 1),
    logs("keep_days", 3650),
    refused("keep_days", 0),
    refused("keep_days", 3651),
    refused("keep_days", 1.5),
    bad(
        "max_total_mb below max_file_mb",
        "logging.max_total_mb",
        setting("logging", {"max_file_mb": 50, "max_total_mb": 20}),
        cant_express="log-total-holds-a-file",
    ),
]
