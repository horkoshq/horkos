"""The text rules for a room's title and a change's reason, and the default title.

clean_title and clean_reason apply the same four steps, in this order, through the shared
character rules of horkos.text_rules, which threads and messages use too:
1. Normalise to NFC, so titles that look the same are stored the same: a decomposed é (e and
   U+0301) becomes the one composed character.
2. Refuse control and format characters: Unicode category Cc other than tab, newline and
   carriage return, and the bidirectional controls U+202A to U+202E and U+2066 to U+2069. The
   message names the code point, such as U+202E. Titles and reasons are shown to people and,
   from P1.4, to agents, and a bidi override can make text read differently from what it holds:
   the "Trojan Source" risk, CVE-2021-42574. Other format characters stay, such as the zero
   width joiner inside an emoji.
3. Collapse every run of whitespace, newlines and tabs included, to one space, and trim both
   ends. Titles and reasons are one line.
4. Refuse an empty result, or one longer than the limit, counted in code points after 1 to 3:
   an emoji such as 🚀 is one.

Text that looks like a secret is P1.3-4's job: it redacts titles and reasons before they reach
the ledger. These rules don't look for secrets. The sources are in horkos.text_rules.
"""

from datetime import UTC, date, datetime, tzinfo
from typing import Literal, Protocol

from horkos.text_rules import (
    BIDI_CONTROLS,
    LINE_WHITESPACE,
    TextError,
    clean_line,
    code_point,
    refused_character,
)

__all__ = ["BIDI_CONTROLS", "KEPT_CONTROLS", "TextError", "code_point", "refused_character"]

KEPT_CONTROLS = LINE_WHITESPACE
"""The Cc characters that are whitespace, and so collapse to a space instead of being refused."""
LONGEST_NUMBER = 2**63 - 1
"""The largest number a room can have: SQLite's largest integer, 19 digits."""
PLACEHOLDERS = ("{number}", "{date}")

type What = Literal["title", "reason"]


def clean_text(text: str, max_chars: int, what: What) -> str:
    """`text` after the four rules, or TextError naming the rule it broke."""
    return clean_line(text, max_chars, what)


def clean_title(text: str, max_chars: int) -> str:
    """A room's title after the text rules, or TextError."""
    return clean_text(text, max_chars, "title")


def clean_reason(text: str, max_chars: int) -> str:
    """A change's reason after the text rules, or TextError."""
    return clean_text(text, max_chars, "reason")


def render_default_title(template: str, number: int, opened: date) -> str:
    """rooms.default_title filled in: {number} is the room's number and {date} the day it was
    opened, in the server's local time, as YYYY-MM-DD. Filled in once, when the room is made."""
    return template.replace("{number}", str(number)).replace("{date}", opened.isoformat())


def longest_default(template: str) -> str:
    """`template` filled in with the longest number there can be, for the config's check that
    a default title always fits rooms.title_max_chars."""
    return render_default_title(template, LONGEST_NUMBER, date(2026, 12, 14))


class TitleSettings(Protocol):
    """What filling in a default title reads of the rooms section."""

    @property
    def default_title(self) -> str: ...
    @property
    def title_max_chars(self) -> int: ...


def filled_title(settings: TitleSettings, number: int, opened: date) -> str:
    """rooms.default_title filled in for room `number`, opened on `opened`, then cleaned."""
    rendered = render_default_title(settings.default_title, number, opened)
    return clean_title(rendered, settings.title_max_chars)


def local_date(micros: int, zone: tzinfo | None) -> date:
    """The day of a ledger time in `zone`; None is this machine's local zone. Python's astimezone
    with no zone takes the system's, which a test pins with an explicit zone instead.
    Source, checked 14 Dec 2026: https://docs.python.org/3/library/datetime.html"""
    return datetime.fromtimestamp(micros / 1_000_000, UTC).astimezone(zone).date()
