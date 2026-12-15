"""The text rules of threads and messages: titles, reasons, ids, tags, and message text.

Titles and reasons follow the rooms' one-line rule (horkos.text_rules.clean_line). An id and a
tag are lowercase ASCII words joined by single hyphens (horkos.text_rules.WORDS); `main` is
reserved for every room's first thread.

An id made from a title (made_id):
1. NFKD, so a letter and its accent come apart: é becomes e and U+0301;
2. drop the combining marks (unicodedata.combining is not 0);
3. lowercase;
4. every run of characters outside a-z and 0-9 becomes one hyphen;
5. trim hyphens;
6. cut at the last hyphen that fits threads.id_max_chars, or at the limit for one long word;
7. thread when nothing is left, and thread again when the result is main;
8. when that id is taken in the room, by an open or a completed thread, add -2, -3 and so on,
   cutting the base so the whole still fits.
So "Café menu: v2!" makes cafe-menu-v2, and "🚀" makes thread.

clean_message, in this order:
1. NFC.
2. Line endings: CRLF and a lone CR become LF, and so do U+2028 and U+2029, so every line break
   is one character.
3. Refuse control characters: Cc other than tab and newline, which refuses ESC and every C0 and
   C1 control, so no message carries an ECMA-48 escape sequence that could rewrite a terminal's
   screen, title or clipboard; and the bidi controls. The message names the code point and line.
4. Trim: blank lines at the start and end, and trailing spaces and tabs on each line. Indentation
   and inner blank lines stay: Markdown and code depend on them.
5. Refuse an empty result, or one longer than messages.max_chars code points.
The text is Markdown as typed (CommonMark 0.31.2, https://spec.commonmark.org/0.31.2/): stored
and returned as it is, and rendered only by the web app (P4.2-1), never by the server.

Sources, checked 14 Dec 2026: https://docs.python.org/3/library/unicodedata.html (NFKD,
combining, category; UCD 17.0.0); U+2028 and U+2029, the Unicode Standard's newline guidelines,
section 5.8 (https://www.unicode.org/versions/latest/); ECMA-48 5th edition; and the sources in
horkos.text_rules.
"""

import re
import unicodedata
from collections.abc import Collection

from horkos.text_rules import (
    TAG_MAX_CHARS,
    WORDS,
    TextError,
    clean_line,
    code_point,
    kind_of,
    nfc,
    refused_character,
)

MAIN = "main"
"""The id of every room's first thread: a rule, never a record."""
MADE = "thread"
"""The id made from a title that leaves nothing, or that would be main."""
OUTSIDE = re.compile(r"[^a-z0-9]+")
LINE_BREAKS = str.maketrans({"\r": "\n", "\u2028": "\n", "\u2029": "\n"})


def clean_title(text: str, max_chars: int) -> str:
    return clean_line(text, max_chars, "title")


def clean_reason(text: str, max_chars: int) -> str:
    return clean_line(text, max_chars, "reason")


def check_id(value: str, max_chars: int) -> str:
    """A thread id given in a request, as it is, or TextError: it's never changed silently."""
    if value == MAIN:
        raise TextError("The id main is every room's first thread.",
                        "give another id, or leave id out to have one made.")  # fmt: skip
    if WORDS.fullmatch(value) is None or len(value) > max_chars:
        raise TextError(
            f"The id isn't a thread id: use lowercase letters and digits in words joined by "
            f"single hyphens, 1 to {max_chars} characters, such as checkout-api.",
            "give an id of that shape, or leave id out to have one made from the title.",
        )
    return value


def check_tag(value: str) -> str:
    """A tag as it is, or TextError."""
    if WORDS.fullmatch(value) is None or len(value) > TAG_MAX_CHARS:
        raise TextError(
            "A tag isn't of the tag shape: lowercase letters and digits in words joined by "
            f"single hyphens, 1 to {TAG_MAX_CHARS} characters, such as backend.",
            "give each tag in that shape.",
        )
    return value


def _fit(words: str, limit: int) -> str:
    """`words` cut at the last hyphen that leaves at most `limit` characters, or at `limit`."""
    if len(words) <= limit:
        return words
    at = words.rfind("-", 0, limit + 1)
    return words[:at] if at > 0 else words[:limit].rstrip("-")


def base_id(title: str, max_chars: int) -> str:
    """The id `title` makes before any collision: steps 1 to 7."""
    decomposed = unicodedata.normalize("NFKD", title)
    folded = "".join(char for char in decomposed if not unicodedata.combining(char))
    words = _fit(OUTSIDE.sub("-", folded.lower()).strip("-"), max_chars)
    return words if words and words != MAIN else MADE


def made_id(title: str, taken: Collection[str], max_chars: int) -> str:
    """The id `title` makes in a room whose ids are `taken`, main included: steps 1 to 8."""
    base = base_id(title, max_chars)
    candidate, number = base, 1
    while candidate in taken:
        number += 1
        suffix = f"-{number}"
        candidate = _fit(base, max_chars - len(suffix)) + suffix
    return candidate


def clean_message(text: str, max_chars: int) -> str:
    """A message's text after the five rules, or TextError naming the rule it broke."""
    text = nfc(text).replace("\r\n", "\n").translate(LINE_BREAKS)
    lines = text.split("\n")
    for number, line in enumerate(lines, 1):
        if (char := refused_character(line, kept="\t")) is not None:
            raise TextError(
                f"The message holds {code_point(char)}, {kind_of(char)}, on line {number}: it "
                "could rewrite or hide what a terminal or a browser shows.",
                "remove it and post the message again.",
            )
    lines = [line.rstrip(" \t") for line in lines]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    text = "\n".join(lines)
    if not text:
        raise TextError("The message is empty.", f"write 1 to {max_chars} characters.")
    if len(text) > max_chars:
        raise TextError(
            f"The message has {len(text)} characters; the most is {max_chars}.",
            "shorten it, or post it as two messages.",
        )
    return text
