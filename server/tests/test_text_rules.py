"""The shared character rules: what rooms, threads and messages all refuse, and how it's named."""

import pytest

from horkos.text_rules import (
    BIDI_CONTROLS,
    TextError,
    clean_line,
    code_point,
    is_refused,
    kind_of,
    nfc,
    refused_character,
)


def test_nfc_composes() -> None:
    assert nfc("e\u0301") == "é"


@pytest.mark.parametrize("char", ["\x00", "\x1b", "\x7f", "\x85", "\x9b", *sorted(BIDI_CONTROLS)])
def test_every_control_and_bidi_character_is_refused(char: str) -> None:
    """The danger: one character that drives a terminal or reorders text slipping through."""
    assert is_refused(char)
    assert refused_character(f"ok{char}ok") == char


def test_whitespace_controls_are_kept_only_when_asked() -> None:
    """A one-line text keeps tab, newline and CR to collapse them; a message keeps tab only, once
    its line breaks are newlines."""
    assert refused_character("a\tb\nc\rd") is None
    assert refused_character("a\tb\nc", kept="\t") == "\n"
    assert refused_character("a\u200db") is None  # A zero width joiner, inside emoji, stays.


def test_names() -> None:
    assert code_point("\u202e") == "U+202E"
    assert code_point("\x1b") == "U+001B"
    assert code_point("\U0001f680") == "U+1F680"
    assert kind_of("\u202e") == "a bidirectional control"
    assert kind_of("\x1b") == "a control character"


def test_clean_line() -> None:
    assert clean_line(" a \n b ", 10, "title") == "a b"
    with pytest.raises(TextError) as refused:
        clean_line("a\x1bb", 10, "title")
    assert refused.value.what == (
        "The title holds U+001B, a control character, which can make text read differently from "
        "what it holds."
    )
    assert refused.value.fix == "remove it and send the title again."
