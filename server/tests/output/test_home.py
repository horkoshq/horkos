from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from horkos import __version__
from horkos.cli import app
from horkos.output import ColorMode, Console, ContextValue, Settings, ToneName
from horkos.output.context import register_context_line
from horkos.output.home import banner_lines, render, show_home

if TYPE_CHECKING:
    from conftest import FakeStream, StreamFactory

runner = CliRunner()
SNAPSHOTS = Path(__file__).parent / "snapshots" / "home"
VERSION = "0.1.0"
WIDTHS = (100, 80, 79, 23)
SGR = re.compile(r"\x1b\[([0-9;]*)m(.*?)\x1b\[0m")
ANY_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")

# name: (stdout is a terminal, settings, environment, encoding)
VARIANTS: dict[str, tuple[bool, Settings, dict[str, str], str]] = {
    "terminal": (True, Settings(), {}, "utf-8"),
    "piped": (False, Settings(), {}, "utf-8"),
    "no-color": (True, Settings(), {"NO_COLOR": "1"}, "utf-8"),
    "color-always": (False, Settings(color=ColorMode.ALWAYS), {}, "utf-8"),
    "no-banner": (True, Settings(), {"HORKOS_NO_BANNER": "1"}, "utf-8"),
    "quiet": (True, Settings(quiet=True), {}, "utf-8"),
    "ascii": (True, Settings(ascii=True), {}, "utf-8"),
    "not-utf8": (True, Settings(), {}, "cp1252"),
}


def home(stream: StreamFactory, width: int, variant: str) -> str:
    tty, settings, environ, encoding = VARIANTS[variant]
    out: FakeStream = stream(tty=tty, encoding=encoding)
    environ = {"COLUMNS": str(width), **environ}
    show_home(Console(settings, stdout=out, environ=environ), VERSION, environ)
    return out.getvalue()


def visible(text: str) -> str:
    return text.replace("\x1b", "\\e")


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("width", WIDTHS)
def test_home_screen_snapshot(stream: StreamFactory, width: int, variant: str) -> None:
    path = SNAPSHOTS / f"{width}-{variant}.txt"
    actual = visible(home(stream, width, variant))
    if os.environ.get("HORKOS_UPDATE_SNAPSHOTS"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(actual, encoding="utf-8", newline="\n")
    assert actual == path.read_text(encoding="utf-8"), (
        f"update with HORKOS_UPDATE_SNAPSHOTS=1: {path}"
    )


def test_the_art_follows_the_width(stream: StreamFactory) -> None:
    assert "@@@@@" in home(stream, 100, "terminal")
    assert "@@@@@" in home(stream, 80, "terminal")
    assert "|--(" in home(stream, 79, "terminal")
    assert "|--(" in home(stream, 24, "terminal")
    assert "@" not in home(stream, 23, "terminal")
    assert banner_lines(23) == []


@pytest.mark.parametrize("variant", ["piped", "no-banner", "quiet"])
def test_no_art_when_piped_or_turned_off_but_the_rest_still_prints(
    stream: StreamFactory, variant: str
) -> None:
    screen = home(stream, 100, variant)
    assert "@" not in screen
    assert screen.startswith(f"   horkos {VERSION}\n")
    assert "   Run horkos <command> --help for details.\n" in screen


def test_colour_is_only_on_the_seal_in_the_banner_and_the_accent_on_commands(
    stream: StreamFactory,
) -> None:
    for width in (100, 79):
        screen = home(stream, width, "terminal")
        banner = len(banner_lines(width))
        for number, line in enumerate(screen.splitlines()):
            segments = SGR.findall(line)
            if number <= banner:
                assert all(code == "36" and set(text) == {"@"} for code, text in segments)
                assert ANY_ESCAPE.sub("", line).count("@") == sum(len(t) for _, t in segments)
            else:
                assert all(code == "36" and text.startswith("horkos ") for code, text in segments)
        assert ANY_ESCAPE.findall(screen)


@pytest.mark.parametrize("variant", ["piped", "no-color"])
@pytest.mark.parametrize("width", WIDTHS)
def test_no_colour_when_piped_or_with_no_color(
    stream: StreamFactory, width: int, variant: str
) -> None:
    assert "\x1b" not in home(stream, width, variant)


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("width", [100, 80])
def test_every_line_fits_in_80_columns_with_no_tabs(
    stream: StreamFactory, width: int, variant: str
) -> None:
    screen = ANY_ESCAPE.sub("", home(stream, width, variant))
    assert "\t" not in screen
    for line in screen.splitlines():
        assert len(line) <= 80, line
        assert line == line.rstrip()
        assert not line or line.startswith("   ")


def test_narrow_screens_wrap_under_their_own_text() -> None:
    screen = render(VERSION, width=40, art=False, color=False)
    assert screen.splitlines()[1:3] == [
        "   Every verdict is bound to the commit",
        "   it was sworn on.",
    ]


def test_the_screen_is_one_write(stream: StreamFactory) -> None:
    writes: list[str] = []
    out = stream(tty=True)
    out.write = writes.append  # type: ignore[method-assign]
    show_home(Console(Settings(), stdout=out, environ={}), VERSION, {})
    assert len(writes) == 1
    assert "\x1b[2J" not in writes[0]
    assert "\r" not in writes[0]


@pytest.mark.usefixtures("clean_registries")
def test_context_lines_show_when_known(stream: StreamFactory) -> None:
    register_context_line("Project", lambda: ContextValue("acme-platform  ~/src/acme"))
    register_context_line("Room", lambda: None)
    register_context_line("Needs you", lambda: ContextValue("3", ToneName.READY))
    screen = home(stream, 80, "piped")
    assert "\n   Project     acme-platform  ~/src/acme\n   Needs you   3\n\n" in screen
    assert "Room" not in screen
    coloured = home(stream, 80, "terminal")
    assert "\x1b[2mNeeds you\x1b[0m   \x1b[35m3\x1b[0m" in coloured
    document = json.loads(runner.invoke(app, ["--json"]).stdout)
    assert document["context"] == [
        {"label": "Project", "value": "acme-platform  ~/src/acme", "tone": None},
        {"label": "Needs you", "value": "3", "tone": "ready"},
    ]


def test_the_context_block_is_left_out_when_nothing_is_known(stream: StreamFactory) -> None:
    screen = home(stream, 80, "piped")
    assert screen.split("\n\n")[1].startswith("   Get started\n")


def test_bare_horkos_piped_prints_the_screen_without_art() -> None:
    result = runner.invoke(app, [], env={"COLUMNS": "100"})
    assert result.exit_code == 0
    assert result.stderr == ""
    assert result.stdout.startswith(f"   horkos {__version__}\n")
    assert "@" not in result.stdout
    assert "     horkos check lines             Find hand-written files over the line limit\n" in (
        result.stdout
    )
    assert "hooks" not in result.stdout


def test_bare_horkos_json_lists_the_groups_and_commands() -> None:
    result = runner.invoke(app, ["--json"])
    assert result.exit_code == 0
    document = json.loads(result.stdout)
    assert document["version"] == __version__
    assert document["tagline"] == "Every verdict is bound to the commit it was sworn on."
    assert document["context"] == []
    assert [group["name"] for group in document["groups"]] == [
        "Get started",
        "Every day",
        "Checks",
        "Try and test",
        "History",
    ]
    assert document["groups"][1]["commands"] == [
        {"command": "horkos rooms", "description": "List the rooms and their status"},
        {"command": "horkos rooms show <room>", "description": "Show a room and its history"},
        {"command": "horkos rooms new", "description": "Open a room"},
        {"command": "horkos rooms rename <room>", "description": "Rename a room"},
        {"command": "horkos rooms pause <room>", "description": "Pause a room"},
        {"command": "horkos rooms resume <room>", "description": "Resume a room"},
        {"command": "horkos rooms end <room>", "description": "End a room for good"},
        {"command": "horkos threads", "description": "List a room's threads"},
        {"command": "horkos post <text>", "description": "Post a message"},
        {"command": "horkos read", "description": "Read a thread's messages"},
        {"command": "horkos files", "description": "List a room's files and its usage"},
        {"command": "horkos open", "description": "Sign a browser in to the room"},
        {"command": "horkos logs", "description": "Read the logs, or one error in full"},
        {"command": "horkos backup", "description": "Make a verified backup"},
        {"command": "horkos restore <file>", "description": "Restore a backup"},
    ]
    assert document["groups"][2]["commands"][0] == {
        "command": "horkos check lines",
        "description": "Find hand-written files over the line limit",
    }


def test_no_art_on_help_or_other_commands() -> None:
    assert "@" not in runner.invoke(app, ["--help"]).stdout
    assert "Every verdict" not in runner.invoke(app, ["check", "--help"]).stdout


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="pseudo-terminals are POSIX only; test_windows_console.py checks a Windows console",
)
@pytest.mark.parametrize(("width", "art"), [(100, "@@@@@"), (70, "|--(")])
def test_a_real_terminal_shows_the_banner(width: int, art: str) -> None:
    assert sys.platform != "win32"  # For the type checker: pty, fcntl and termios are POSIX only.
    import fcntl
    import pty
    import struct
    import termios

    leader, follower = pty.openpty()
    fcntl.ioctl(follower, termios.TIOCSWINSZ, struct.pack("HHHH", 50, width, 0, 0))
    environ = {
        key: value
        for key, value in os.environ.items()
        if key not in ("NO_COLOR", "HORKOS_NO_BANNER", "COLUMNS", "TERM")
    }
    with subprocess.Popen(
        [sys.executable, "-m", "horkos"],
        stdout=follower,
        stderr=subprocess.PIPE,
        env=environ,
    ) as process:
        os.close(follower)
        output = b""
        try:
            while chunk := os.read(leader, 4096):
                output += chunk
        except OSError:  # Linux raises EIO once the terminal's last writer closes it.
            pass
        finally:
            os.close(leader)
        _, errors = process.communicate(timeout=60)
    assert process.returncode == 0, errors
    text = output.decode().replace("\r\n", "\n")
    assert art in ANY_ESCAPE.sub("", text)
    assert "\x1b[36m@" in text
    assert all(len(ANY_ESCAPE.sub("", line)) <= min(width, 80) for line in text.splitlines())
