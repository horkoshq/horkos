"""The Windows console code in `horkos.output.terminal`, on a real Windows console.

Each test starts a probe in a new console (CREATE_NEW_CONSOLE), as opening a terminal window
would. Its standard output is then a console, not a pipe, so the real GetConsoleMode and
SetConsoleMode calls run. The probe reads the console's screen buffer back with
ReadConsoleOutputCharacterW and ReadConsoleOutputAttribute, and writes what it found to a file,
because nothing the console shows reaches the test's own output.

On Linux and macOS, test_home.py runs the same banner check in a pseudo-terminal.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="the Windows console API exists only on Windows"
)

# Runs in the new console. ctypes code stays in this string, so the type checker, which runs on
# Linux, never sees Windows-only names.
PROBE = r"""
import ctypes, json, subprocess, sys
from ctypes import wintypes
from horkos.output.terminal import (
    ENABLE_VIRTUAL_TERMINAL_PROCESSING, ColorMode, _windows_console_api, is_tty,
    terminal_width, use_ascii, use_color, windows_ansi,
)

class COORD(ctypes.Structure):
    _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]

class SMALL_RECT(ctypes.Structure):
    _fields_ = [(name, wintypes.SHORT) for name in ("Left", "Top", "Right", "Bottom")]

class INFO(ctypes.Structure):
    _fields_ = [("size", COORD), ("cursor", COORD), ("attributes", wintypes.WORD),
                ("window", SMALL_RECT), ("maximum", COORD)]

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GetStdHandle.restype = wintypes.HANDLE
get_mode, _ = _windows_console_api()
fd = sys.stdout.fileno()
report = {"before": get_mode(fd), "tty": is_tty(sys.stdout)}
report["ansi"] = windows_ansi(sys.stdout)
report["after"] = get_mode(fd)
report["color"] = use_color(ColorMode.AUTO, sys.stdout, {})
report["ascii"] = use_ascii(False, sys.stdout)
report["width"] = terminal_width(sys.stdout, {})
sys.stdout.flush()
# A new console's buffer can be no taller than its window, 30 rows: make room for every line the
# command prints, so the first ones haven't scrolled away when the buffer is read back.
kernel32.SetConsoleScreenBufferSize.argtypes = [wintypes.HANDLE, COORD]
out = INFO()
kernel32.GetConsoleScreenBufferInfo(wintypes.HANDLE(kernel32.GetStdHandle(-11)), ctypes.byref(out))
tall = COORD(out.size.X, max(out.size.Y, 500))
report["buffer"] = kernel32.SetConsoleScreenBufferSize(kernel32.GetStdHandle(-11), tall) != 0
if sys.argv[2:]:
    report["code"] = subprocess.run(sys.argv[2:], timeout=120).returncode
handle = kernel32.GetStdHandle(-11)
info = INFO()
kernel32.GetConsoleScreenBufferInfo(wintypes.HANDLE(handle), ctypes.byref(info))
lines = []
for row in range(info.cursor.Y + 1):
    text = ctypes.create_unicode_buffer(info.size.X)
    cells = (wintypes.WORD * info.size.X)()
    read = wintypes.DWORD()
    where = COORD(0, row)
    kernel32.ReadConsoleOutputCharacterW(
        wintypes.HANDLE(handle), text, info.size.X, where, ctypes.byref(read))
    kernel32.ReadConsoleOutputAttribute(
        wintypes.HANDLE(handle), cells, info.size.X, where, ctypes.byref(read))
    lines.append({"text": text.value[: info.size.X].rstrip(), "colors": [c & 0xF for c in cells]})
report["lines"] = lines
with open(sys.argv[1], "w", encoding="utf-8") as handle_out:
    json.dump(report, handle_out)
"""

# The console's colour index for SGR 36, cyan: FOREGROUND_GREEN | FOREGROUND_BLUE.
CYAN = 0x3


def in_new_console(tmp_path: Path, *command: str) -> dict[str, Any]:
    out = tmp_path / "report.json"
    environ = {
        key: value
        for key, value in os.environ.items()
        if key not in ("NO_COLOR", "HORKOS_NO_BANNER", "COLUMNS", "TERM", "PYTHONIOENCODING")
    }
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    completed = subprocess.run(  # noqa: S603
        [sys.executable, "-c", PROBE, str(out), *command],
        env=environ,
        creationflags=flags,
        timeout=180,
        check=False,
    )
    assert out.exists(), f"the probe wrote no report (exit code {completed.returncode})"
    return json.loads(out.read_text(encoding="utf-8"))


def test_a_console_gets_virtual_terminal_processing_and_colour(tmp_path: Path) -> None:
    report = in_new_console(tmp_path)
    assert report["tty"] is True
    assert isinstance(report["before"], int), "standard output is not a console"
    assert report["ansi"] is True
    assert report["after"] & 0x0004, "SetConsoleMode did not turn on VT processing"
    assert report["color"] is True
    # The console takes any character, so Python writes it as UTF-8 and symbols stay Unicode.
    assert report["ascii"] is False
    assert report["width"] > 0


def test_a_real_console_shows_the_banner_in_colour(tmp_path: Path) -> None:
    report = in_new_console(tmp_path, sys.executable, "-m", "horkos")
    assert report.get("code") == 0
    assert report["buffer"], "the probe couldn't make room for the whole home screen"
    lines = [line for line in report["lines"] if line["text"]]
    texts = [line["text"] for line in lines]
    assert any("Every verdict is bound to the commit" in text for text in texts), texts
    art = next(line for line in lines if "@" in line["text"])
    # The console drew the escape codes as colour: no escape text is left on screen.
    assert art["colors"][art["text"].index("@")] == CYAN
    assert not any("\x1b" in text or "[36m" in text for text in texts)
    assert all(len(text) <= min(report["width"], 80) for text in texts)


def test_a_pipe_is_not_a_console(tmp_path: Path) -> None:
    from horkos.output.terminal import windows_ansi

    read, write = os.pipe()
    with os.fdopen(read, "rb"), os.fdopen(write, "w") as pipe:
        assert windows_ansi(pipe) is False
    with (tmp_path / "out.txt").open("w") as file:
        assert windows_ansi(file) is False
