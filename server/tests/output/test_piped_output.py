"""Output into a pipe or a file, in a code page that can't hold every character.

On Windows, Python encodes output that doesn't go to a console with the ANSI code page, such as
cp1252, and the program reading it decodes with that code page too. `PYTHONIOENCODING` sets the
same encoding on every system, so these tests run the real CLI, in a real subprocess, everywhere.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

# A name the Windows code pages can't hold: a check mark and a CJK character.
NAME = "✓-日.txt"
ESCAPED = "\\u2713-\\u65e5.txt"


@pytest.fixture
def long_file_repo(tmp_path: Path) -> Path:
    """A git repository with one untracked file over the line limit, named `NAME`."""
    root = tmp_path / "repo"
    root.mkdir()
    git_init = ["git", "init", "--quiet", str(root)]
    subprocess.run(git_init, check=True, timeout=60)  # noqa: S603
    (root / NAME).write_text("".join(f"{n}\n" for n in range(600)))
    return root


def environment(encoding: str | None) -> dict[str, str]:
    environ = {
        key: value
        for key, value in os.environ.items()
        if key not in ("PYTHONIOENCODING", "PYTHONUTF8", "NO_COLOR") and not key.startswith("GIT_")
    }
    if encoding is not None:
        environ["PYTHONIOENCODING"] = encoding
    return environ


def check_lines(root: Path, encoding: str | None, to_file: bool) -> bytes:
    """Run `horkos check lines` with stdout into a pipe, or into a file, and return its bytes."""
    argv = [sys.executable, "-m", "horkos", "check", "lines"]
    environ = environment(encoding)
    if to_file:
        target = root.parent / "out.txt"
        with target.open("wb") as handle:
            completed = subprocess.run(  # noqa: S603
                argv, cwd=root, env=environ, stdout=handle, stderr=subprocess.PIPE, timeout=60
            )
        output = target.read_bytes()
    else:
        completed = subprocess.run(  # noqa: S603
            argv, cwd=root, env=environ, capture_output=True, timeout=60
        )
        output = completed.stdout
    assert completed.returncode == 1, completed.stderr
    return output


@pytest.mark.parametrize("to_file", [False, True], ids=["piped", "redirected"])
def test_a_code_page_gets_ascii_symbols_and_escapes(long_file_repo: Path, to_file: bool) -> None:
    output = check_lines(long_file_repo, "cp1252", to_file)
    # Every byte is valid in the code page that the reader decodes with.
    text = output.decode("cp1252")
    assert text.startswith(f"[x] {ESCAPED}   600 lines"), text
    assert "?" not in text


@pytest.mark.parametrize("to_file", [False, True], ids=["piped", "redirected"])
def test_utf8_keeps_the_symbols_and_the_name(long_file_repo: Path, to_file: bool) -> None:
    text = check_lines(long_file_repo, "utf-8", to_file).decode("utf-8")
    assert text.startswith(f"✗ {NAME}   600 lines"), text


def test_the_systems_own_pipe_encoding_round_trips(long_file_repo: Path) -> None:
    # No override: on Windows this is the ANSI code page, elsewhere usually UTF-8.
    probe = [sys.executable, "-c", "import sys; print(sys.stdout.encoding)"]
    encoding = subprocess.run(  # noqa: S603
        probe, env=environment(None), capture_output=True, text=True, check=True, timeout=60
    ).stdout.strip()
    text = check_lines(long_file_repo, None, to_file=False).decode(encoding)
    utf8 = encoding.replace("-", "").lower() == "utf8"
    expected = f"✗ {NAME}" if utf8 else f"[x] {ESCAPED}"
    assert text.startswith(expected), (encoding, text)
