"""The text rules for a room's title and a change's reason, and the default title.

clean_title and clean_reason apply the same four steps, in this order:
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
the ledger. These rules don't look for secrets.

Sources, checked 14 Dec 2026: NFC, UAX #15 revision 58 (https://www.unicode.org/reports/tr15/)
and https://docs.python.org/3/library/unicodedata.html; the general categories Cc and Cf, from
the same page; the bidi controls, UAX #9 revision 52 (https://www.unicode.org/reports/tr9/); and
CVE-2021-42574 (https://nvd.nist.gov/vuln/detail/CVE-2021-42574).
"""

import unicodedata
from datetime import UTC, date, datetime, tzinfo
from typing import Literal, Protocol

BIDI_CONTROLS = frozenset(map(chr, (*range(0x202A, 0x202F), *range(0x2066, 0x206A))))
"""LRE, RLE, PDF, LRO and RLO, then LRI, RLI, FSI and PDI: they reorder the text around them."""
KEPT_CONTROLS = frozenset("\t\n\r")
"""The Cc characters that are whitespace, and so collapse to a space instead of being refused."""
LONGEST_NUMBER = 2**63 - 1
"""The largest number a room can have: SQLite's largest integer, 19 digits."""
PLACEHOLDERS = ("{number}", "{date}")

type What = Literal["title", "reason"]


class TextError(ValueError):
    """A title or reason broke a text rule: `what` happened and the `fix`, in plain words."""

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.what, self.fix = what, fix


def refused_character(text: str) -> str | None:
    """The first character in `text` the rules refuse, or None."""
    for char in text:
        if char in BIDI_CONTROLS:
            return char
        if unicodedata.category(char) == "Cc" and char not in KEPT_CONTROLS:
            return char
    return None


def code_point(char: str) -> str:
    """A character's code point as Unicode writes it: U+202E."""
    return f"U+{ord(char):04X}"


def clean_text(text: str, max_chars: int, what: What) -> str:
    """`text` after the four rules, or TextError naming the rule it broke."""
    text = unicodedata.normalize("NFC", text)
    if (char := refused_character(text)) is not None:
        kind = "a bidirectional control" if char in BIDI_CONTROLS else "a control character"
        raise TextError(
            f"The {what} holds {code_point(char)}, {kind}, which can make text read differently "
            "from what it holds.",
            f"remove it and send the {what} again.",
        )
    text = " ".join(text.split())
    if not text:
        raise TextError(f"The {what} is empty.", f"give a {what} of 1 to {max_chars} characters.")
    if len(text) > max_chars:
        raise TextError(
            f"The {what} has {len(text)} characters; the most is {max_chars}.",
            f"shorten it to {max_chars} characters or fewer.",
        )
    return text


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
