from __future__ import annotations

import io
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from horkos.output.terminal import (
    ENABLE_VIRTUAL_TERMINAL_PROCESSING,
    ColorMode,
    GetMode,
    SetMode,
    clean,
    enable_vt,
    is_tty,
    is_utf8,
    terminal_width,
    use_ascii,
    use_color,
    windows_ansi,
    write,
)

if TYPE_CHECKING:
    from conftest import StreamFactory


def always(_stream: object) -> bool:
    return True


def never(_stream: object) -> bool:
    return False


@pytest.mark.parametrize(
    ("mode", "tty", "environ", "expected"),
    [
        (ColorMode.AUTO, True, {}, True),
        (ColorMode.AUTO, False, {}, False),
        (ColorMode.AUTO, True, {"NO_COLOR": "1"}, False),
        (ColorMode.AUTO, True, {"NO_COLOR": ""}, False),
        (ColorMode.AUTO, True, {"TERM": "dumb"}, False),
        (ColorMode.AUTO, True, {"TERM": "xterm-256color"}, True),
        (ColorMode.ALWAYS, False, {"NO_COLOR": "1", "TERM": "dumb"}, True),
        (ColorMode.ALWAYS, True, {"NO_COLOR": "1"}, True),
        (ColorMode.NEVER, True, {}, False),
    ],
)
def test_use_color(
    stream: StreamFactory,
    mode: ColorMode,
    tty: bool,
    environ: dict[str, str],
    expected: bool,
) -> None:
    assert use_color(mode, stream(tty=tty), environ, always) is expected


def test_a_windows_console_without_ansi_gets_no_colour(stream: StreamFactory) -> None:
    assert use_color(ColorMode.AUTO, stream(tty=True), {}, never) is False
    assert use_color(ColorMode.ALWAYS, stream(tty=True), {}, never) is False
    # Into a pipe, --color=always keeps the escapes: something else will show them.
    assert use_color(ColorMode.ALWAYS, stream(tty=False), {}, never) is True


def test_windows_ansi_is_true_off_windows(stream: StreamFactory) -> None:
    assert windows_ansi(stream(), platform="linux") is True
    assert windows_ansi(stream(), platform="darwin") is True


class FakeConsole:
    def __init__(self, mode: int | None, settable: bool = True) -> None:
        self.mode = mode
        self.settable = settable
        self.set_to: int | None = None

    def get_mode(self, _fd: int) -> int | None:
        return self.mode

    def set_mode(self, _fd: int, mode: int) -> bool:
        self.set_to = mode
        return self.settable

    def api(self) -> tuple[GetMode, SetMode]:
        return self.get_mode, self.set_mode


class FilenoStream(io.StringIO):
    def fileno(self) -> int:
        return 7


def test_windows_ansi_turns_on_virtual_terminal_processing() -> None:
    console = FakeConsole(0x0003)
    assert windows_ansi(FilenoStream(), platform="win32", api=console.api) is True
    assert console.set_to == 0x0003 | ENABLE_VIRTUAL_TERMINAL_PROCESSING


def test_windows_ansi_falls_back_when_it_cannot() -> None:
    assert windows_ansi(FilenoStream(), "win32", FakeConsole(0, settable=False).api) is False
    assert windows_ansi(FilenoStream(), "win32", FakeConsole(None).api) is False
    # A stream with no file descriptor, such as a StringIO, is not a console.
    assert windows_ansi(io.StringIO(), "win32", FakeConsole(0).api) is False

    def broken() -> tuple[GetMode, SetMode]:
        raise OSError("no console API")

    assert windows_ansi(FilenoStream(), "win32", broken) is False


def test_enable_vt_leaves_a_console_that_already_has_it() -> None:
    console = FakeConsole(ENABLE_VIRTUAL_TERMINAL_PROCESSING)
    assert enable_vt(1, console.get_mode, console.set_mode) is True
    assert console.set_to is None

    def failing(_fd: int) -> int | None:
        raise OSError("bad handle")

    assert enable_vt(1, failing, console.set_mode) is False


def test_is_tty_and_is_utf8(stream: StreamFactory) -> None:
    assert is_tty(stream(tty=True)) is True
    assert is_tty(object()) is False
    closed = io.StringIO()
    closed.close()
    assert is_tty(closed) is False
    assert is_utf8(stream(encoding="UTF8")) is True
    assert is_utf8(stream(encoding="cp1252")) is False
    assert is_utf8(stream(encoding="no-such-codec")) is False
    assert is_utf8(io.StringIO()) is True


def test_use_ascii(stream: StreamFactory) -> None:
    assert use_ascii(False, stream()) is False
    assert use_ascii(True, stream()) is True
    assert use_ascii(False, stream(encoding="cp437")) is True


def test_terminal_width_comes_from_the_terminal_then_columns_then_80(
    stream: StreamFactory, tmp_path: Path
) -> None:
    # A fake terminal has no file descriptor, so COLUMNS decides.
    assert terminal_width(stream(tty=True), {"COLUMNS": "100"}) == 100
    assert terminal_width(stream(tty=False), {"COLUMNS": "23"}) == 23
    assert terminal_width(stream(tty=False), {"COLUMNS": "wide"}) == 80
    assert terminal_width(stream(tty=False), {"COLUMNS": "0"}) == 80
    assert terminal_width(stream(tty=False), {}) == 80
    # A regular file is not a terminal, and os.get_terminal_size fails on one.
    with (tmp_path / "out.txt").open("w") as file:
        assert terminal_width(file, {"COLUMNS": "50"}) == 50

    class TtyFile(io.StringIO):
        def isatty(self) -> bool:
            return True

        def fileno(self) -> int:
            return file_fd

    with (tmp_path / "fd.txt").open("w") as handle:
        file_fd = handle.fileno()
        assert terminal_width(TtyFile(), {"COLUMNS": "61"}) == 61


def test_clean_removes_control_characters_and_bidi_overrides() -> None:
    assert clean("a\x1b[31mb\nc\rd\te\x7ff\x85g") == "a[31mbcdefg"
    assert clean("x\u202eevil\u2066y") == "xevily"
    assert clean("caf\u00e9 \u2713 \u00b7") == "caf\u00e9 \u2713 \u00b7"


def test_write_escapes_what_the_encoding_cannot_hold(stream: StreamFactory) -> None:
    latin = stream(encoding="latin-1")
    write(latin, "\u2713 caf\u00e9 \u65e5\n")
    assert latin.getvalue() == "\\u2713 caf\u00e9 \\u65e5\n"
    unknown = stream(encoding="no-such-codec")
    write(unknown, "\u2713 ok\n")
    assert unknown.getvalue() == "\\u2713 ok\n"
    utf8 = stream()
    write(utf8, "\u2713\n")
    assert utf8.getvalue() == "\u2713\n"
