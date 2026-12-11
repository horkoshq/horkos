import pytest

from gatehouse.checks.annotations import (
    error_command,
    escape_data,
    escape_property,
    violation_annotation,
)
from gatehouse.checks.lines import Violation

# Undo the escapes as GitHub's runner does (ActionCommand.cs in actions/runner).
_DATA_UNESCAPES = (("%0D", "\r"), ("%0A", "\n"), ("%25", "%"))
_PROPERTY_UNESCAPES = (("%0D", "\r"), ("%0A", "\n"), ("%3A", ":"), ("%2C", ","), ("%25", "%"))


def _unescape(value: str, unescapes: tuple[tuple[str, str], ...]) -> str:
    for old, new in unescapes:
        value = value.replace(old, new)
    return value


def parse_command(line: str) -> tuple[str, dict[str, str], str]:
    """Parse one log line the way the runner parses a `::command props::data` workflow command."""
    assert "\n" not in line
    assert "\r" not in line
    assert line.startswith("::")
    end = line.index("::", 2)
    info = line[2:end]
    name, _, props = info.partition(" ")
    properties: dict[str, str] = {}
    for prop in props.split(","):
        key, _, value = prop.partition("=")
        properties[key] = _unescape(value, _PROPERTY_UNESCAPES)
    return name, properties, _unescape(line[end + 2 :], _DATA_UNESCAPES)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("plain/path.py", "plain/path.py"),
        ("100%", "100%25"),
        ("%0A", "%250A"),
        ("a\rb\nc", "a%0Db%0Ac"),
        ("a:b,c", "a:b,c"),
    ],
)
def test_escape_data(value: str, expected: str) -> None:
    assert escape_data(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("plain/path.py", "plain/path.py"),
        ("100%", "100%25"),
        ("a\rb\nc", "a%0Db%0Ac"),
        ("a:b,c", "a%3Ab%2Cc"),
        ("%3A", "%253A"),
    ],
)
def test_escape_property(value: str, expected: str) -> None:
    assert escape_property(value) == expected


def test_violation_annotation_points_at_the_first_line_past_the_limit() -> None:
    assert violation_annotation(Violation("src/big.py", 742)) == (
        "::error file=src/big.py,line=501,title=File over 500 lines"
        "::src/big.py is 742 lines (limit 500)"
    )


@pytest.mark.parametrize(
    "path",
    [
        "evil\n::warning::injected.py",
        "evil\r::add-mask::x.py",
        "a,line=1,title=fake::not the message.py",
        "dir:with:colons/x,y.py",
        "100%0A%25.py",
        "::stop-commands::token",
    ],
)
def test_crafted_file_names_cannot_inject_commands(path: str) -> None:
    line = violation_annotation(Violation(path, 501))
    name, properties, message = parse_command(line)
    assert name == "error"
    assert properties == {"file": path, "line": "501", "title": "File over 500 lines"}
    assert message == f"{path} is 501 lines (limit 500)"


def test_error_command_keeps_property_order() -> None:
    line = error_command({"title": "T", "file": "f"}, "m")
    assert line == "::error title=T,file=f::m"
