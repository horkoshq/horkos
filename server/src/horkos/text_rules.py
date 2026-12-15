"""The character rules every text people type is held to, shared by rooms, threads and messages.

- NFC: text that looks the same is stored the same. A decomposed é (e and U+0301) becomes the one
  composed character.
- Refused characters: Unicode category Cc, apart from the whitespace a rule keeps, and the
  bidirectional controls U+202A to U+202E and U+2066 to U+2069. Cc holds ESC (U+001B), which
  starts every ECMA-48 control sequence (CSI moves the cursor and recolours, OSC sets the window
  title or writes the clipboard), and the C1 controls U+0080 to U+009F, which a terminal may read
  as those sequences in one byte. A bidi control makes text read differently from what it holds:
  the "Trojan Source" risk, CVE-2021-42574. Other format characters stay, such as the zero width
  joiner inside an emoji.
- code_point names a character as Unicode writes it, U+202E, so a refusal never prints the
  character it refuses.

clean_line is the one-line rule of titles and reasons: these, then every run of whitespace
collapsed to one space, then a length in code points. Message text has its own rule, built on
these (horkos.threads.text.clean_message).

Sources, checked 14 Dec 2026: NFC, UAX #15 (https://www.unicode.org/reports/tr15/) and
https://docs.python.org/3/library/unicodedata.html (UCD 17.0.0: normalize, category); the general
categories Cc and Cf, from the same page; the bidi controls, UAX #9 revision 52
(https://www.unicode.org/reports/tr9/); ECMA-48 5th edition, "Control functions for coded
character sets" (https://ecma-international.org/publications-and-standards/standards/ecma-48/);
and CVE-2021-42574 (https://nvd.nist.gov/vuln/detail/CVE-2021-42574).
"""

import re
import unicodedata
from collections.abc import Iterable

BIDI_CONTROLS = frozenset(map(chr, (*range(0x202A, 0x202F), *range(0x2066, 0x206A))))
"""LRE, RLE, PDF, LRO and RLO, then LRI, RLI, FSI and PDI: they reorder the text around them."""
LINE_WHITESPACE = frozenset("\t\n\r")
"""The Cc characters a one-line text keeps, since they collapse to a space."""
WORDS = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
"""Lowercase ASCII letters and digits in words joined by single hyphens: the shape of a thread id
and of a tag, here so the config and horkos.threads check the same one."""
TAG_MAX_CHARS = 24
"""The longest tag, in characters."""


class TextError(ValueError):
    """A text broke a rule: `what` happened and the `fix`, in plain words."""

    def __init__(self, what: str, fix: str) -> None:
        super().__init__(what)
        self.what, self.fix = what, fix


def nfc(text: str) -> str:
    """`text` in Unicode Normalization Form C."""
    return unicodedata.normalize("NFC", text)


def is_refused(char: str, kept: Iterable[str] = LINE_WHITESPACE) -> bool:
    """Whether the rules refuse `char`: a bidi control, or a Cc character not in `kept`."""
    if char in BIDI_CONTROLS:
        return True
    return unicodedata.category(char) == "Cc" and char not in frozenset(kept)


def refused_character(text: str, kept: Iterable[str] = LINE_WHITESPACE) -> str | None:
    """The first character in `text` the rules refuse, keeping the Cc characters in `kept`."""
    keep = frozenset(kept)
    return next((char for char in text if is_refused(char, keep)), None)


def code_point(char: str) -> str:
    """A character's code point as Unicode writes it: U+202E."""
    return f"U+{ord(char):04X}"


def kind_of(char: str) -> str:
    """How a refused character is named in a message."""
    return "a bidirectional control" if char in BIDI_CONTROLS else "a control character"


def clean_line(text: str, max_chars: int, what: str) -> str:
    """`text` as one line: NFC, refused characters refused, whitespace collapsed, and 1 to
    `max_chars` code points, or TextError naming the rule it broke. `what` names the text in
    messages: title or reason."""
    text = nfc(text)
    if (char := refused_character(text)) is not None:
        raise TextError(
            f"The {what} holds {code_point(char)}, {kind_of(char)}, which can make text read "
            "differently from what it holds.",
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
