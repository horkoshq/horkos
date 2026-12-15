"""The title and reason rules: NFC, refused characters, one line, and the length in code points."""

from datetime import UTC, date

import pytest

from horkos.config import RoomsSection
from horkos.rooms.text import (
    BIDI_CONTROLS,
    TextError,
    clean_reason,
    clean_title,
    code_point,
    filled_title,
    local_date,
    longest_default,
    refused_character,
    render_default_title,
)
from tests.rooms.kit import LOCAL_DAY, START, ZONE


def test_a_decomposed_accent_is_stored_composed() -> None:
    """Two titles that look the same must be stored the same, or a rename to the same title
    would write an event."""
    assert clean_title("Cafe\u0301", 80) == clean_title("Café", 80) == "Café"


@pytest.mark.parametrize("char", ["\u0007", "\u0000", "\u007f", "\u0085", "\u001b"])
def test_a_control_character_is_refused_by_its_code_point(char: str) -> None:
    """A control character in a title can rewrite a terminal; the message names it."""
    with pytest.raises(TextError) as refused:
        clean_title(f"Search{char}tuning", 80)
    assert refused.value.what == (
        f"The title holds {code_point(char)}, a control character, which can make text read "
        "differently from what it holds."
    )
    assert refused.value.fix == "remove it and send the title again."


@pytest.mark.parametrize("char", sorted(BIDI_CONTROLS))
def test_each_bidi_control_is_refused(char: str) -> None:
    """A bidi override makes text read differently from what it holds (CVE-2021-42574)."""
    with pytest.raises(TextError, match=f"U\\+{ord(char):04X}, a bidirectional control"):
        clean_reason(f"ok {char}gnissap", 500)


def test_the_nine_bidi_controls_are_the_embeddings_overrides_and_isolates() -> None:
    """The list is exactly U+202A to U+202E and U+2066 to U+2069, no more and no fewer."""
    assert sorted(map(code_point, BIDI_CONTROLS)) == [
        "U+202A", "U+202B", "U+202C", "U+202D", "U+202E",
        "U+2066", "U+2067", "U+2068", "U+2069",
    ]  # fmt: skip


def test_tabs_and_line_breaks_collapse_instead_of_being_refused() -> None:
    """A pasted title with line breaks becomes one line, not a refusal."""
    assert clean_title("\tSearch\r\n\n tuning  ", 80) == "Search tuning"
    assert refused_character("a\tb\nc\rd") is None


def test_every_kind_of_whitespace_collapses_to_one_space() -> None:
    """No-break spaces and line separators would make two titles that look alike differ."""
    assert clean_reason("Waiting\u00a0on\u2028the  keys", 500) == "Waiting on the keys"


def test_a_joiner_inside_an_emoji_is_kept() -> None:
    """Format characters other than the bidi controls stay: the family emoji needs its ZWJs."""
    family = "\U0001f468\u200d\U0001f469\u200d\U0001f467"
    assert clean_title(f"Team {family}", 80) == f"Team {family}"


@pytest.mark.parametrize("text", ["", "   ", "\n\t "])
def test_an_empty_result_is_refused(text: str) -> None:
    """A title of only spaces would list as nothing."""
    with pytest.raises(TextError) as refused:
        clean_title(text, 80)
    assert (refused.value.what, refused.value.fix) == (
        "The title is empty.",
        "give a title of 1 to 80 characters.",
    )


def test_the_limit_counts_code_points_after_cleaning() -> None:
    """At the limit is taken; one more is refused, with the count and the most."""
    assert clean_title("x" * 80, 80) == "x" * 80
    assert clean_title("  " + "x" * 80 + "  ", 80) == "x" * 80
    with pytest.raises(TextError) as refused:
        clean_reason("x" * 501, 500)
    assert refused.value.what == "The reason has 501 characters; the most is 500."
    assert refused.value.fix == "shorten it to 500 characters or fewer."


def test_an_emoji_is_one_character() -> None:
    """Length is in code points, not bytes: a rocket is one of the 10."""
    assert clean_title("\U0001f680" * 10, 10) == "\U0001f680" * 10
    with pytest.raises(TextError):
        clean_title("\U0001f680" * 11, 10)


def test_the_default_title_fills_in_number_and_date() -> None:
    """{number} and {date}, as many times as they appear, and nothing else."""
    filled = render_default_title("Room {number} ({date}), {number}", 7, date(2026, 12, 14))
    assert filled == "Room 7 (2026-12-14), 7"


def test_the_longest_default_has_nineteen_digits() -> None:
    """The config's check fills in the largest number SQLite can give."""
    assert longest_default("R{number}") == "R9223372036854775807"


def test_a_filled_title_is_cleaned() -> None:
    """The default is held to the title rules: spaces around a placeholder collapse."""
    settings = RoomsSection(default_title="Room   {number}  on {date}")
    assert filled_title(settings, 3, date(2026, 12, 9)) == "Room 3 on 2026-12-09"


def test_the_local_date_is_the_zones_day() -> None:
    """{date} is the day where the server runs: 09:00 UTC is still the day before at -10:00."""
    assert str(local_date(START, ZONE)) == LOCAL_DAY
    assert str(local_date(START, UTC)) == "2026-12-10"
