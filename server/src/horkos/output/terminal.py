"""What the terminal can show: colour, Unicode and width, and how to write to it safely.

The rules come from design/guidelines/05-terminal-and-cli.md, "No-colour and plain fallbacks":

- Colour is on only when the stream is a terminal. `NO_COLOR` (any value, even empty) and
  `TERM=dumb` turn it off. `--color=always` or `--color=never` overrides all of that.
- Symbols fall back to ASCII when the stream's encoding is not UTF-8, or with `--ascii`.
- Text the stream's encoding can't hold is written as a backslash escape, such as `\\u2713`, so a
  file name piped through a Windows code page stays whole and can still be found.
- The width comes from the terminal, then `COLUMNS`, then 80.

On Windows, a console shows colour only once virtual terminal processing is on for it. The kit
turns it on with SetConsoleMode, from the standard library's ctypes, and prints no colour when
that fails, as it does on consoles older than Windows 10.
"""

import codecs
import os
import sys
import unicodedata
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import TextIO

DEFAULT_WIDTH = 80

# The console mode flag that makes a Windows console read ANSI escape sequences.
ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004

# Unicode format characters that reorder text on screen, so a file name could hide what it is.
_BIDI_CONTROLS = frozenset(
    chr(code) for code in (0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A))
)

GetMode = Callable[[int], int | None]
SetMode = Callable[[int, int], bool]


class ColorMode(StrEnum):
    """The values of `--color`."""

    AUTO = "auto"
    ALWAYS = "always"
    NEVER = "never"


def is_tty(stream: object) -> bool:
    """Return whether `stream` is a terminal. A closed or detached stream is not."""
    isatty = getattr(stream, "isatty", None)
    if not callable(isatty):
        return False
    try:
        return bool(isatty())
    except (OSError, ValueError):
        return False


def is_utf8(stream: object) -> bool:
    """Return whether text written to `stream` is encoded as UTF-8.

    A stream with no encoding, such as `io.StringIO`, holds text and can take any character.
    """
    encoding = getattr(stream, "encoding", None)
    if not isinstance(encoding, str) or not encoding:
        return True
    try:
        return codecs.lookup(encoding).name == "utf-8"
    except LookupError:
        return False


def enable_vt(fd: int, get_mode: GetMode, set_mode: SetMode) -> bool:
    """Turn on virtual terminal processing for the console on `fd`. Return whether it is on.

    `get_mode` returns the console mode, or None when `fd` is not a console. `set_mode` sets it.
    """
    try:
        mode = get_mode(fd)
        if mode is None:
            return False
        if mode & ENABLE_VIRTUAL_TERMINAL_PROCESSING:
            return True
        return set_mode(fd, mode | ENABLE_VIRTUAL_TERMINAL_PROCESSING)
    except OSError:
        return False


def _windows_console_api() -> tuple[GetMode, SetMode]:  # pragma: no cover - Windows only
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        def get_mode(fd: int) -> int | None:
            mode = wintypes.DWORD()
            if not kernel32.GetConsoleMode(msvcrt.get_osfhandle(fd), ctypes.byref(mode)):
                return None
            return int(mode.value)

        def set_mode(fd: int, mode: int) -> bool:
            return bool(kernel32.SetConsoleMode(msvcrt.get_osfhandle(fd), mode))

        return get_mode, set_mode
    raise OSError("the console API is only on Windows")


def windows_ansi(
    stream: object,
    platform: str = sys.platform,
    api: Callable[[], tuple[GetMode, SetMode]] = _windows_console_api,
) -> bool:
    """Return whether ANSI escapes written to `stream` will show as colour.

    Everywhere but Windows they do. On Windows, virtual terminal processing is turned on for a
    console; when that fails, the answer is no.
    """
    if platform != "win32":
        return True
    fileno = getattr(stream, "fileno", None)
    try:
        fd = fileno() if callable(fileno) else None
        if not isinstance(fd, int):
            return False
        get_mode, set_mode = api()
    except (OSError, ValueError):
        return False
    return enable_vt(fd, get_mode, set_mode)


def use_color(
    mode: ColorMode,
    stream: object,
    environ: Mapping[str, str],
    windows: Callable[[object], bool] | None = None,
) -> bool:
    """Decide whether output to `stream` gets colour. `windows` defaults to `windows_ansi`."""
    if mode is ColorMode.NEVER:
        return False
    tty = is_tty(stream)
    if mode is ColorMode.AUTO and ("NO_COLOR" in environ or environ.get("TERM") == "dumb"):
        return False
    if mode is ColorMode.AUTO and not tty:
        return False
    # Escapes into a pipe or a file are kept with --color=always: something else will show them.
    return not tty or (windows or windows_ansi)(stream)


def use_ascii(flag: bool, stream: object) -> bool:
    """Decide whether symbols print as their ASCII fallback."""
    return flag or not is_utf8(stream)


def terminal_width(stream: object, environ: Mapping[str, str]) -> int:
    """Return the width to lay out for: the terminal's, then `COLUMNS`, then 80."""
    if is_tty(stream):
        fileno = getattr(stream, "fileno", None)
        try:
            fd = fileno() if callable(fileno) else None
            columns = os.get_terminal_size(fd).columns if isinstance(fd, int) else 0
        except (OSError, ValueError):
            columns = 0
        if columns > 0:
            return columns
    value = environ.get("COLUMNS", "").strip()
    if value.isdigit() and int(value) > 0:
        return int(value)
    return DEFAULT_WIDTH


def clean(text: str) -> str:
    """Remove control characters and bidirectional overrides from text that came from outside.

    File names, package names and command output can hold escape sequences, line breaks or bidi
    overrides that would move the cursor, recolour the terminal, forge a line or hide a name.
    """
    return "".join(
        char for char in text if unicodedata.category(char) != "Cc" and char not in _BIDI_CONTROLS
    )


def write(stream: TextIO, text: str) -> None:
    """Write `text` to `stream` in one call, escaping any character its encoding can't hold.

    On Windows, output into a pipe or a file is encoded with the ANSI code page, such as cp1252,
    while the console itself takes any character. The program reading the pipe decodes with that
    code page too, so the output stays in it: symbols already fall back to ASCII (`use_ascii`),
    and any other character outside the code page becomes `\\u2713`, never a lossy `?`.
    """
    encoding = getattr(stream, "encoding", None)
    if isinstance(encoding, str) and encoding and not is_utf8(stream):
        try:
            text = text.encode(encoding, "backslashreplace").decode(encoding)
        except LookupError:
            text = text.encode("ascii", "backslashreplace").decode("ascii")
    stream.write(text)
    stream.flush()
