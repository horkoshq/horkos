"""ask_line: a line of text asked for at a terminal, such as a reason, and never from a script."""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

import pytest

from horkos.output import Console, Settings, ask_line

if TYPE_CHECKING:
    from conftest import FakeStream, StreamFactory

QUESTION = "Why are you ending R-4?"


class Keyboard(io.StringIO):
    """Standard input that is a terminal, with what the operator types."""

    def isatty(self) -> bool:
        return True


def make(stream: StreamFactory) -> tuple[Console, FakeStream]:
    out = stream(tty=False)
    return Console(Settings(), stdout=out, stderr=stream(tty=False), environ={}), out


@pytest.mark.parametrize(("typed", "answer"), [("Shipped\n", "Shipped"), ("  two words \n",
                         "two words"), ("\n", "")])  # fmt: skip
def test_the_line_typed_comes_back_trimmed(stream: StreamFactory, typed: str, answer: str) -> None:
    """A reason with stray spaces is recorded as the person meant it; Enter alone is empty."""
    console, out = make(stream)
    assert ask_line(console, QUESTION, stdin=Keyboard(typed)) == answer
    assert out.getvalue() == f"{QUESTION} "


def test_closed_input_is_empty_and_ends_the_line(stream: StreamFactory) -> None:
    """Ctrl-D at the prompt answers nothing, and the next output starts on its own line."""
    console, out = make(stream)
    assert ask_line(console, QUESTION, stdin=Keyboard("")) == ""
    assert out.getvalue() == f"{QUESTION} \n"


def test_a_script_is_never_asked(stream: StreamFactory) -> None:
    """A pipe can't answer a question meant for a person: None, and nothing printed, so the
    caller refuses with the flag that gives the answer."""
    console, out = make(stream)
    assert ask_line(console, QUESTION, stdin=io.StringIO("piped\n")) is None
    assert out.getvalue() == ""
