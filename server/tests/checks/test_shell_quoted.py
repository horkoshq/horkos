"""The `gh pr edit` fix quotes the title for the shell someone on that system most likely uses.

The quoting is checked by real shells: each title goes through bash and sh, and through Windows
PowerShell 5.1 and PowerShell 7 where they are installed, into a program that writes back the
argument it got.
"""

from __future__ import annotations

import base64
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from horkos.checks.commit_title_cli import shell_quoted

TITLES = [
    "feat: added stuff",
    "fix: don't stop",
    "fix: costs $5, `x`, \\ and ! and %PATH%",
    "fix: it\u2019s typographic \u2018quoted\u2019",
    'fix: show "this"',
    "fix: ends in a backslash \\",
]
ECHO = "import json, pathlib, sys; pathlib.Path(sys.argv[1]).write_text(json.dumps(sys.argv[2:]))"


def test_posix_quoting() -> None:
    assert shell_quoted("feat: added stuff", "linux") == "'feat: added stuff'"
    assert shell_quoted("fix: don't", "darwin") == "'fix: don'\\''t'"
    assert shell_quoted('fix: "$HOME" `x` !', "linux") == "'fix: \"$HOME\" `x` !'"


def test_powershell_quoting() -> None:
    assert shell_quoted("feat: added stuff", "win32") == "'feat: added stuff'"
    assert shell_quoted("fix: don't", "win32") == "'fix: don''t'"
    assert shell_quoted("fix: it\u2019s", "win32") == "'fix: it\u2019\u2019s'"
    assert shell_quoted("fix: $HOME `x` %PATH%", "win32") == "'fix: $HOME `x` %PATH%'"
    assert shell_quoted('fix: show "this"', "win32") is None
    assert shell_quoted("fix: a\\b", "win32") == "'fix: a\\b'"
    assert shell_quoted("fix: ends in \\", "win32") is None


def test_a_plain_title_reads_the_same_in_every_shell() -> None:
    assert shell_quoted("feat(web): add a board", "linux") == shell_quoted(
        "feat(web): add a board", "win32"
    )


def received(argv: list[str], out: Path) -> list[str]:
    subprocess.run(argv, check=True, capture_output=True, timeout=120)  # noqa: S603
    return json.loads(out.read_text())


def posix_shells() -> list[str]:
    return [shell for shell in ("bash", "sh") if sys.platform != "win32" and shutil.which(shell)]


NO_POSIX_SHELL = pytest.mark.skip(reason="on Windows the fix is quoted for PowerShell: see below")


@pytest.mark.parametrize("shell", posix_shells() or [pytest.param("bash", marks=NO_POSIX_SHELL)])
@pytest.mark.parametrize("title", TITLES)
def test_a_posix_shell_passes_the_title_unchanged(shell: str, title: str, tmp_path: Path) -> None:
    out = tmp_path / "argv.json"
    quoted = shell_quoted(title, "linux")
    assert quoted is not None
    line = f"{shlex.quote(sys.executable)} -c {shlex.quote(ECHO)} {shlex.quote(str(out))} {quoted}"
    assert received([shell, "-c", line], out) == [title]


def powershells() -> list[str]:
    names = ("powershell.exe", "pwsh") if sys.platform == "win32" else ("pwsh",)
    return [name for name in names if shutil.which(name)]


@pytest.mark.parametrize(
    "shell", powershells() or [pytest.param("pwsh", marks=pytest.mark.skip(reason="no PowerShell"))]
)
@pytest.mark.parametrize("title", TITLES)
def test_powershell_passes_the_title_unchanged(shell: str, title: str, tmp_path: Path) -> None:
    quoted = shell_quoted(title, "win32")
    if quoted is None:
        return  # The fix then names no command to quote: see test_commit_title_cli.py.
    out = tmp_path / "argv.json"

    def literal(text: str) -> str:
        return "'" + text.replace("'", "''") + "'"

    command = f"& {literal(sys.executable)} -c {literal(ECHO)} {literal(str(out))} {quoted}"
    # -EncodedCommand takes the command as UTF-16LE in base64, so no outer quoting gets in the way.
    encoded = base64.b64encode(command.encode("utf-16-le")).decode()
    argv = [shell, "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    assert received(argv, out) == [title]
