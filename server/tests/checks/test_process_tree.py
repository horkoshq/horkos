"""Tests for horkos.checks.process_tree, with the Windows code paths simulated.

The real timeout path, on the system the tests run on, is in test_regenerate.py: it checks that a
grandchild of the command stops too. Here the Windows branches run on any system: the process
group options, and stopping a tree with `taskkill /F /T`, with a stand-in for taskkill.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from horkos.checks import process_tree
from horkos.checks.process_tree import (
    CREATE_NEW_PROCESS_GROUP,
    Finished,
    GroupOptions,
    new_group_options,
    resolve_program,
    run_with_timeout,
    stop_tree,
)

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="uses POSIX process groups")
SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]


def sleeper(*, new_session: bool = False) -> subprocess.Popen[bytes]:
    return subprocess.Popen(  # noqa: S603
        SLEEPER, stdin=subprocess.DEVNULL, start_new_session=new_session
    )


class FakeTaskkill:
    """Records each call. With `kill_group`, it stops the process group, as taskkill /T would."""

    def __init__(self, *, kill_group: bool = False, error: Exception | None = None) -> None:
        self.calls: list[list[str]] = []
        self.kill_group = kill_group
        self.error = error

    def __call__(self, argv: list[str], **_: Any) -> None:
        self.calls.append(argv)
        if self.error is not None:
            raise self.error
        if self.kill_group:
            assert sys.platform != "win32"  # Only the POSIX-only test below sets kill_group.
            os.killpg(int(argv[-1]), signal.SIGKILL)


def test_windows_starts_a_new_process_group() -> None:
    assert new_group_options("win32") == GroupOptions(creationflags=CREATE_NEW_PROCESS_GROUP)
    assert getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200) == CREATE_NEW_PROCESS_GROUP


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_linux_and_macos_start_a_new_session(platform: str) -> None:
    assert new_group_options(platform) == GroupOptions(start_new_session=True)


def test_windows_stops_the_tree_with_taskkill() -> None:
    process = sleeper()
    taskkill = FakeTaskkill()
    stop_tree(process, "win32", taskkill)
    assert taskkill.calls == [["taskkill", "/F", "/T", "/PID", str(process.pid)]]
    # The stand-in stopped nothing, so the kill after it stopped the command itself.
    assert process.returncode is not None


@pytest.mark.parametrize(
    "error", [FileNotFoundError("taskkill"), subprocess.TimeoutExpired("taskkill", 30)]
)
def test_windows_still_stops_the_command_when_taskkill_fails(error: Exception) -> None:
    process = sleeper()
    stop_tree(process, "win32", FakeTaskkill(error=error))
    assert process.returncode is not None


@posix_only
def test_linux_and_macos_stop_the_group() -> None:
    assert sys.platform != "win32"  # For the type checker: os.killpg is POSIX only.
    process = sleeper(new_session=True)
    stop_tree(process, sys.platform)
    assert process.returncode == -signal.SIGKILL


@posix_only
def test_a_group_that_already_ended_is_not_an_error() -> None:
    assert sys.platform != "win32"  # For the type checker: os.killpg is POSIX only.
    process = sleeper(new_session=True)
    os.killpg(process.pid, signal.SIGKILL)
    process.wait()
    stop_tree(process, sys.platform)


@posix_only
def test_the_windows_timeout_path_stops_the_whole_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Popen refuses creationflags outside Windows, so the command starts in a session of its own,
    # and the stand-in for taskkill stops that session's group, as taskkill /T stops the tree.
    def posix_group(platform: str) -> GroupOptions:
        return GroupOptions(start_new_session=True)

    monkeypatch.setattr(process_tree, "new_group_options", posix_group)
    taskkill = FakeTaskkill(kill_group=True)
    tool = Path(__file__).resolve().parent / "fixtures" / "gen_tool.py"
    beat = tmp_path / "beat.txt"
    finished = run_with_timeout(
        [sys.executable, str(tool), "tree", str(beat)], tmp_path, 2, "win32", taskkill
    )
    assert finished.returncode is None
    assert len(taskkill.calls) == 1
    assert taskkill.calls[0][:4] == ["taskkill", "/F", "/T", "/PID"]
    assert beat.exists(), "the grandchild never started, so the test proves nothing"
    time.sleep(0.5)
    size = beat.stat().st_size
    time.sleep(1)
    assert beat.stat().st_size == size, "a child of the command outlived the timeout"


def test_a_finished_command_returns_its_code_and_output(tmp_path: Path) -> None:
    code = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(4)"
    finished = run_with_timeout([sys.executable, "-c", code], tmp_path, 30)
    assert finished.returncode == 4
    assert sorted(finished.output.decode().split()) == ["err", "out"]
    assert finished == Finished(4, finished.output)


def test_programs_are_found_on_path_and_by_their_path(tmp_path: Path) -> None:
    assert resolve_program("horkos-test-no-such-program", tmp_path) is None
    assert resolve_program("missing/program", tmp_path) is None
    assert resolve_program(Path(sys.executable).as_posix(), tmp_path) is not None


def test_standard_error_can_be_kept_apart(tmp_path: Path) -> None:
    code = "import sys; print('out'); print('err', file=sys.stderr)"
    finished = run_with_timeout([sys.executable, "-c", code], tmp_path, 30, merge_stderr=False)
    assert (finished.returncode, finished.output.split(), finished.errors.split()) == (
        0,
        [b"out"],
        [b"err"],
    )
