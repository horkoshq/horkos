"""Message text printed in a terminal: each character the rules refuse is shown as its code point,
so a ledger written by anything else still can't drive the terminal."""

import io

from horkos.output import Console, Settings
from horkos.threads.printing import print_text, shown


def test_every_refused_character_is_shown_by_its_code_point() -> None:
    """The danger: an ESC sequence clearing the screen or setting the title, a C1 CSI, a CR that
    overwrites the line, or a bidi override, reaching the terminal raw."""
    assert shown("a\x1b[2Jb") == "a[U+001B][2Jb"
    assert shown("\x9b31mred") == "[U+009B]31mred"
    assert shown("over\rwrite") == "over[U+000D]write"
    assert shown("x\u202ey\u2066z") == "x[U+202E]y[U+2066]z"
    assert shown("sep\u2028line\u2029") == "sep[U+2028]line[U+2029]"
    assert shown("\tindent stays, as does 🚀 and é") == "\tindent stays, as does 🚀 and é"


def test_print_text_indents_each_line_and_prints_nothing_for_json() -> None:
    out = io.StringIO()
    print_text(Console(Settings(), stdout=out, environ={}), "one\n\n    code\x1b]0;pwned\x07")
    assert out.getvalue() == "  one\n\n      code[U+001B]]0;pwned[U+0007]\n"
    quiet = io.StringIO()
    print_text(Console(Settings(json=True), stdout=quiet, environ={}), "one")
    assert quiet.getvalue() == ""
