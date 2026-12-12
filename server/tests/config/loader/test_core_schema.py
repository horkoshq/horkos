"""YAML 1.2's core schema, as the table in YAML 1.2.2 section 10.3.2 gives it."""

import math

import pytest

from horkos.config.loader.core_schema import resolve_plain


@pytest.mark.parametrize("text", ["null", "Null", "NULL", "~", ""])
def test_null(text: str) -> None:
    assert resolve_plain(text) is None


@pytest.mark.parametrize(("text", "value"), [("true", True), ("True", True), ("TRUE", True)])
def test_true(text: str, value: bool) -> None:
    assert resolve_plain(text) is value


@pytest.mark.parametrize("text", ["false", "False", "FALSE"])
def test_false(text: str) -> None:
    assert resolve_plain(text) is False


@pytest.mark.parametrize(
    ("text", "value"),
    [("0", 0), ("8800", 8800), ("-12", -12), ("+12", 12), ("010", 10), ("0o14", 12), ("0x1F", 31)],
)
def test_integers(text: str, value: int) -> None:
    result = resolve_plain(text)
    assert result == value
    assert type(result) is int


@pytest.mark.parametrize(
    ("text", "value"),
    [("3.10", 3.1), (".5", 0.5), ("1.", 1.0), ("-1.5e3", -1500.0), ("1e3", 1000.0), ("+.5", 0.5)],
)
def test_floats(text: str, value: float) -> None:
    result = resolve_plain(text)
    assert result == value
    assert type(result) is float


@pytest.mark.parametrize(
    ("text", "value"),
    [(".inf", math.inf), (".Inf", math.inf), ("+.INF", math.inf), ("-.inf", -math.inf)],
)
def test_infinity(text: str, value: float) -> None:
    assert resolve_plain(text) == value


@pytest.mark.parametrize("text", [".nan", ".NaN", ".NAN"])
def test_not_a_number(text: str) -> None:
    result = resolve_plain(text)
    assert isinstance(result, float)
    assert math.isnan(result)


@pytest.mark.parametrize(
    "text",
    [
        # YAML 1.1 read these as bools, octals, sexagesimals and dates. YAML 1.2 reads them as text.
        "yes", "no", "on", "off", "y", "n", "Yes", "NO", "On",
        "0o", "0x", "0b101", "0o19", "1_000", "12:30", "2026-12-12", "1.2.3",
        "nan", "inf", ".infinity", "tRUE", "nULL", "Acme", "~/code/acme", "- 1",
    ],
)  # fmt: skip
def test_everything_else_is_text(text: str) -> None:
    assert resolve_plain(text) == text


def test_a_number_too_long_for_python_stays_text() -> None:
    digits = "1" * 5000
    assert resolve_plain(digits) == digits
