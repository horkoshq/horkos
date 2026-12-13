from __future__ import annotations

import io
import threading
from typing import TYPE_CHECKING

import pytest
import typer

from horkos.output import Console, ContextValue, Settings, ToneName, confirm, confirm_typed
from horkos.output.context import context_lines, register_context_line, resolve

if TYPE_CHECKING:
    from conftest import FakeStream, StreamFactory

TIP = "a3f9c21e0b7d44e19c2f8a6b5d1e0f73c4a9b812"


class Keyboard(io.StringIO):
    """Standard input that is a terminal, with what the operator types."""

    def isatty(self) -> bool:
        return True


def make(stream: StreamFactory) -> tuple[Console, FakeStream, FakeStream]:
    out, err = stream(tty=False), stream(tty=False)
    return Console(Settings(), stdout=out, stderr=err, environ={}), out, err


def test_typed_confirmation_matches(stream: StreamFactory) -> None:
    console, out, _ = make(stream)
    assert confirm_typed(console, TIP, 9, action="give GO", stdin=Keyboard("a3f9c21e0\n"))
    assert out.getvalue() == (f"{TIP}\nType a3f9c21e0 to give GO, or press Enter to cancel: ")


@pytest.mark.parametrize("typed", ["\n", "a3f9c21e\n", "A3F9C21E0\n", "a3f9c21e0b\n", ""])
def test_typed_confirmation_mismatch_cancels(stream: StreamFactory, typed: str) -> None:
    console, out, _ = make(stream)
    assert not confirm_typed(console, TIP, 9, action="give GO", stdin=Keyboard(typed))
    if not typed:  # Closed input ends the prompt's line.
        assert out.getvalue().endswith("cancel: \n")


def test_typed_confirmation_refuses_without_a_terminal(stream: StreamFactory) -> None:
    console, out, err = make(stream)
    with pytest.raises(typer.Exit) as raised:
        confirm_typed(console, TIP, 9, action="give GO", stdin=io.StringIO("a3f9c21e0\n"))
    assert raised.value.exit_code == 4
    assert out.getvalue() == ""
    assert err.getvalue().splitlines() == [
        "error: confirmation needs a terminal: type a3f9c21e0 to give GO.",
        "fix: run the command again in an interactive terminal. It can't be confirmed from a "
        "script or a pipe.",
        "code: input.needs-terminal",
    ]


def test_typed_confirmation_strips_control_characters_and_survives_a_read_error(
    stream: StreamFactory,
) -> None:
    class Broken(Keyboard):
        def readline(self, size: int | None = -1, /) -> str:
            raise OSError("gone")

    console, out, _ = make(stream)
    assert not confirm_typed(console, "ab\x1b[2Jcd", 4, action="go", stdin=Broken())
    assert out.getvalue().startswith("ab[2Jcd\nType ab[2 to go")


def test_typed_confirmation_needs_enough_characters(stream: StreamFactory) -> None:
    console, _, _ = make(stream)
    with pytest.raises(ValueError, match="9 characters of a 3-character value"):
        confirm_typed(console, "abc", 9, action="go", stdin=Keyboard())
    with pytest.raises(ValueError, match="0 characters"):
        confirm_typed(console, "abc", 0, action="go", stdin=Keyboard())


def test_no_context_line_is_known_today() -> None:
    assert context_lines() == []
    assert resolve() == []


@pytest.mark.usefixtures("clean_registries")
def test_context_lines_show_only_known_values_in_time() -> None:
    release = threading.Event()

    def slow() -> ContextValue:
        release.wait(5)
        return ContextValue("late")

    def broken() -> ContextValue:
        raise RuntimeError("no room")

    register_context_line("Project", lambda: ContextValue("acme-platform  ~/src/acme"))
    register_context_line("Room", slow, timeout=0.05)
    register_context_line("Needs you", lambda: ContextValue("3", ToneName.READY))
    register_context_line("Broken", broken)
    register_context_line("Unknown", lambda: None)
    register_context_line("Empty", lambda: ContextValue(""))
    try:
        assert resolve() == [
            ("Project", ContextValue("acme-platform  ~/src/acme")),
            ("Needs you", ContextValue("3", ToneName.READY)),
        ]
    finally:
        release.set()


@pytest.mark.usefixtures("clean_registries")
def test_registering_a_label_again_replaces_it() -> None:
    register_context_line("Room", lambda: ContextValue("a"))
    register_context_line("Room", lambda: ContextValue("b"))
    assert [line.label for line in context_lines()] == ["Room"]
    assert resolve() == [("Room", ContextValue("b"))]
    with pytest.raises(ValueError, match="above zero"):
        register_context_line("Room", lambda: None, timeout=0)


QUESTION = "Apply these changes to horkos.yaml?"


@pytest.mark.parametrize("typed", ["y\n", "Y\n", "yes\n", " YES \n"])
def test_a_question_is_yes_only_for_y_or_yes(stream: StreamFactory, typed: str) -> None:
    console, out, _ = make(stream)
    assert confirm(console, QUESTION, stdin=Keyboard(typed))
    assert out.getvalue() == f"{QUESTION} [y/N] "


@pytest.mark.parametrize("typed", ["\n", "n\n", "no\n", "yep\n", ""])
def test_a_question_is_no_for_anything_else(stream: StreamFactory, typed: str) -> None:
    console, out, _ = make(stream)
    assert not confirm(console, QUESTION, stdin=Keyboard(typed))
    if not typed:  # Closed input ends the prompt's line.
        assert out.getvalue() == f"{QUESTION} [y/N] \n"


def test_a_question_refuses_without_a_terminal(stream: StreamFactory) -> None:
    console, out, err = make(stream)
    with pytest.raises(typer.Exit) as raised:
        confirm(console, QUESTION, stdin=io.StringIO("y\n"))
    assert raised.value.exit_code == 4
    assert out.getvalue() == ""
    assert err.getvalue().splitlines() == [
        f"error: this needs an answer from a terminal: {QUESTION}",
        "fix: pass --yes to answer yes without a terminal, or run the command again in an "
        "interactive terminal.",
        "code: input.needs-terminal",
    ]
