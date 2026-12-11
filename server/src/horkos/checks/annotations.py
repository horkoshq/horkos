"""Write check results as GitHub Actions workflow commands, so they show inline on a pull request.

File names come from pull requests, so every value is escaped the way GitHub's runner unescapes it:
`%`, `\\r` and `\\n` in the message, and also `:` and `,` in a property. Escaped this way, no file
name can end the command early, add a property or start a new command on a line of its own.
"""

from enum import StrEnum

from horkos.checks.lines import MAX_LINES, Violation

# `%` comes first, so that the `%` of the escapes added after it is not escaped again.
_DATA_ESCAPES = (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"))
_PROPERTY_ESCAPES = (*_DATA_ESCAPES, (":", "%3A"), (",", "%2C"))

LIMIT_TITLE = f"File over {MAX_LINES} lines"


class OutputFormat(StrEnum):
    """How a check reports what it finds: plain lines, or GitHub Actions error annotations."""

    TEXT = "text"
    GITHUB = "github"


def _replace_all(value: str, escapes: tuple[tuple[str, str], ...]) -> str:
    for old, new in escapes:
        value = value.replace(old, new)
    return value


def escape_data(value: str) -> str:
    """Escape the message of a workflow command: the text after the second `::`."""
    return _replace_all(value, _DATA_ESCAPES)


def escape_property(value: str) -> str:
    """Escape the value of a workflow command property, such as `file=` or `title=`."""
    return _replace_all(value, _PROPERTY_ESCAPES)


def error_command(properties: dict[str, str], message: str) -> str:
    """Return one `::error` workflow command with `properties` in order, then `message`."""
    fields = ",".join(f"{name}={escape_property(value)}" for name, value in properties.items())
    return f"::error {fields}::{escape_data(message)}"


def violation_annotation(violation: Violation) -> str:
    """Return the `::error` command for a file over the limit, on its first line past the limit."""
    return error_command(
        {"file": violation.path, "line": str(MAX_LINES + 1), "title": LIMIT_TITLE},
        f"{violation.path} is {violation.lines} lines (limit {MAX_LINES})",
    )
