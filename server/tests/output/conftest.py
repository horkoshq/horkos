"""Streams that look like a terminal, or a pipe, for the output kit's tests.

Test modules import these only for type checking, because pytest's importlib mode does not put this
directory on the import path. The fixtures build them.
"""

import io
from collections.abc import Callable, Iterator

import pytest

from horkos.output import commands, context, terminal


class FakeStream(io.StringIO):
    """A text stream with a chosen encoding that says whether it is a terminal."""

    def __init__(self, tty: bool, encoding: str = "utf-8") -> None:
        super().__init__()
        self.tty = tty
        self._encoding = encoding

    def isatty(self) -> bool:
        return self.tty

    @property
    def encoding(self) -> str:  # type: ignore[override]
        return self._encoding


type StreamFactory = Callable[..., FakeStream]


@pytest.fixture
def stream() -> StreamFactory:
    """Make a fake stream: `stream(tty=True, encoding="utf-8")`."""

    def make(tty: bool = True, encoding: str = "utf-8") -> FakeStream:
        return FakeStream(tty, encoding)

    return make


@pytest.fixture
def clean_registries() -> Iterator[None]:
    """Restore the home screen's commands and context lines after a test changes them."""
    saved = commands.home_commands()
    yield
    commands._HOME[:] = saved  # pyright: ignore[reportPrivateUsage]
    context.clear_context_lines()


@pytest.fixture(autouse=True)
def fake_terminals_show_colour(monkeypatch: pytest.MonkeyPatch) -> None:
    """A `FakeStream` that says it is a terminal stands for one that shows colour, on every system.

    On Windows the real check asks the console API, which has no handle for a StringIO, so it would
    say no. test_terminal.py tests that check itself, and test_windows_console.py a real console.
    """
    real = terminal.windows_ansi

    def windows_ansi(stream: object) -> bool:
        return isinstance(stream, FakeStream) or real(stream)

    monkeypatch.setattr(terminal, "windows_ansi", windows_ansi)
