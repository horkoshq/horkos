"""How an unquoted YAML value becomes null, a bool, a number or text: YAML 1.2's core schema.

The rules are the table in YAML 1.2.2, section 10.3.2, written out here so that nothing else
can widen them: not ruamel.yaml's resolver, which also reads dates, and not a %YAML 1.1 line,
which would turn yes, no, on, off and 010 back into bools and octals. A value that matches
no rule is text.
"""

import math
import re

type Scalar = bool | int | float | str | None
"""A single value, as YAML 1.2's core schema reads it."""

_NULL = re.compile(r"null|Null|NULL|~|")
_TRUE = re.compile(r"true|True|TRUE")
_FALSE = re.compile(r"false|False|FALSE")
_DECIMAL = re.compile(r"[-+]?[0-9]+")
_OCTAL = re.compile(r"0o[0-7]+")
_HEXADECIMAL = re.compile(r"0x[0-9a-fA-F]+")
_FLOAT = re.compile(r"[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?")
_INFINITY = re.compile(r"([-+]?)(?:\.inf|\.Inf|\.INF)")
_NOT_A_NUMBER = re.compile(r"\.nan|\.NaN|\.NAN")


def resolve_plain(text: str) -> Scalar:
    """Read the text of an unquoted value, such as 8800, true, 3.10 or ~, by the core schema."""
    if _NULL.fullmatch(text):
        return None
    if _TRUE.fullmatch(text):
        return True
    if _FALSE.fullmatch(text):
        return False
    try:
        return _number(text)
    except ValueError:
        # Python refuses to read integers of more than 4300 digits. Such a value is no setting,
        # so it stays text and validation names it.
        return text


def _number(text: str) -> Scalar:
    if _DECIMAL.fullmatch(text):
        return int(text, 10)
    if _OCTAL.fullmatch(text):
        return int(text[2:], 8)
    if _HEXADECIMAL.fullmatch(text):
        return int(text[2:], 16)
    if _FLOAT.fullmatch(text):
        return float(text)
    if match := _INFINITY.fullmatch(text):
        return -math.inf if match[1] == "-" else math.inf
    if _NOT_A_NUMBER.fullmatch(text):
        return math.nan
    return text
