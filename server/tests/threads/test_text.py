"""The text rules of threads and messages: message text, ids, tags, and ids made from titles."""

import pytest

from horkos.text_rules import TextError
from horkos.threads.text import (
    base_id,
    check_id,
    check_tag,
    clean_message,
    clean_reason,
    clean_title,
    made_id,
)


def test_a_message_is_nfc() -> None:
    """The danger: two posts that look alike stored differently, so a search misses one."""
    assert clean_message("Cafe\u0301", 100) == "Café"


@pytest.mark.parametrize("ending", ["\r\n", "\r", "\u2028", "\u2029", "\n"])
def test_every_line_ending_becomes_one_newline(ending: str) -> None:
    """The danger: a lone CR returning the cursor to overwrite a line, or a separator a
    terminal shows as nothing at all."""
    assert clean_message(f"one{ending}two", 100) == "one\ntwo"


@pytest.mark.parametrize(
    ("text", "point", "line"),
    [
        ("fine\n\x1b[2Jgone", "U+001B", 2),  # ESC: erases the screen in a terminal.
        ("a\x9b31m", "U+009B", 1),  # C1 CSI: the same, in one character.
        ("x\n\ny\u202eevil", "U+202E", 3),  # RLO: reverses what follows.
        ("bell\x07", "U+0007", 1),
        ("next\x85line", "U+0085", 1),
    ],
)
def test_control_and_bidi_characters_are_refused_by_code_point_and_line(
    text: str, point: str, line: int
) -> None:
    """The danger: a message that rewrites, recolours or reorders what a reader sees."""
    with pytest.raises(TextError) as refused:
        clean_message(text, 100)
    assert refused.value.what.startswith(f"The message holds {point}, ")
    assert f"on line {line}:" in refused.value.what
    assert refused.value.fix == "remove it and post the message again."


def test_indentation_tabs_and_inner_blank_lines_stay() -> None:
    """The danger: trimming that breaks a code block or a Markdown list."""
    text = "Steps:\n\n\tone\n    code()\n\n- two"
    assert clean_message(text, 100) == text


def test_trailing_spaces_and_blank_edges_go() -> None:
    assert clean_message("\n \n  Hello  \t\nthere \n\n\t\n", 100) == "  Hello\nthere"


def test_an_empty_message_is_refused() -> None:
    with pytest.raises(TextError, match=r"The message is empty\."):
        clean_message(" \n\t\r\n ", 100)


def test_the_length_is_counted_in_code_points_after_trimming() -> None:
    """At the limit it posts; one more is refused with the count. 🚀 is one."""
    assert clean_message("🚀" * 100 + "   ", 100) == "🚀" * 100
    with pytest.raises(TextError) as refused:
        clean_message("x" * 101, 100)
    assert refused.value.what == "The message has 101 characters; the most is 100."


def test_titles_and_reasons_are_one_line() -> None:
    assert clean_title("  Checkout \n API ", 80) == "Checkout API"
    assert clean_reason("Shipped\tin 2.4", 500) == "Shipped in 2.4"
    with pytest.raises(TextError, match=r"The title has 11 characters; the most is 10\."):
        clean_title("x" * 11, 10)
    with pytest.raises(TextError, match="The reason holds U\\+202E"):
        clean_reason("a\u202eb", 500)


@pytest.mark.parametrize("given", ["checkout-api", "a", "v2", "42", "x" * 40])
def test_a_given_id_of_the_shape_is_kept(given: str) -> None:
    assert check_id(given, 40) == given


@pytest.mark.parametrize(
    "given", ["Checkout-API", "checkout_api", "-x", "x-", "a--b", "a b", "é", "", "x" * 41]
)
def test_a_given_id_of_another_shape_is_refused(given: str) -> None:
    """The danger: an id changed silently, so the reference someone wrote down is wrong."""
    with pytest.raises(TextError, match="The id isn't a thread id"):
        check_id(given, 40)


def test_main_is_never_a_given_id() -> None:
    with pytest.raises(TextError, match=r"The id main is every room's first thread\."):
        check_id("main", 40)


@pytest.mark.parametrize("tag", ["backend", "release-2", "x" * 24])
def test_a_tag_of_the_shape_is_kept(tag: str) -> None:
    assert check_tag(tag) == tag


@pytest.mark.parametrize("tag", ["Backend", "back end", "x" * 25, "", "-a"])
def test_a_tag_of_another_shape_is_refused(tag: str) -> None:
    with pytest.raises(TextError, match="A tag isn't of the tag shape"):
        check_tag(tag)


MADE = [
    ("Checkout API", "checkout-api"),
    ("Café menu: v2!", "cafe-menu-v2"),
    ("Ångström über naïve", "angstrom-uber-naive"),
    ("🚀", "thread"),
    ("!!!", "thread"),
    ("Main", "thread"),
    ("MAIN!", "thread"),
    ("Main menu", "main-menu"),
    ("42 answers", "42-answers"),
    ("2026 Q1 plan", "2026-q1-plan"),
    ("a/b\\c  d", "a-b-c-d"),
    ("ﬁle ①", "file-1"),  # NFKD folds the ligature and the circled digit.
    ("Rewrite the checkout flow for mobile users today", "rewrite-the-checkout-flow-for-mobile"),
    ("x" * 50, "x" * 40),
]


@pytest.mark.parametrize(("title", "expected"), MADE)
def test_an_id_made_from_a_title(title: str, expected: str) -> None:
    """The table the reference page shows: accents, an emoji only, digits first, punctuation,
    main, and a long title cut at a hyphen."""
    assert made_id(title, {"main"}, 40) == expected
    assert base_id(title, 40) == expected


@pytest.mark.parametrize(
    ("taken", "limit", "expected"),
    [
        ({"checkout-api"}, 40, "checkout-api-2"),
        ({"checkout-api", "checkout-api-2"}, 40, "checkout-api-3"),
        ({"checkout-api", "checkout-api-2"}, 12, "checkout-2"),  # Cut so the whole fits.
        ({"checkout-api"}, 13, "checkout-2"),
        ({"checkout-api", *(f"checkout-api-{n}" for n in range(2, 10))}, 40, "checkout-api-10"),
    ],
)
def test_a_taken_id_gets_the_next_number(taken: set[str], limit: int, expected: str) -> None:
    """The danger: a made id that reuses a completed thread's, so two threads share a stream.
    `taken` holds open and completed ids alike."""
    assert made_id("Checkout API", taken | {"main"}, limit) == expected


def test_a_long_single_word_is_cut_hard_and_numbered_to_fit() -> None:
    assert made_id("y" * 30, {"main", "y" * 8}, 8) == "y" * 6 + "-2"


def test_thread_is_numbered_when_taken() -> None:
    assert made_id("🚀", {"main", "thread"}, 40) == "thread-2"
