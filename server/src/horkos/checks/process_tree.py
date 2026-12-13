"""Run one command, without a shell, and stop it and everything it started if it runs too long.

The command starts in a process group of its own: a new session on Linux and macOS, a new
process group on Windows. On a timeout, the whole tree is stopped: with SIGKILL to the group on
Linux and macOS, and with `taskkill /F /T` on Windows, which ends the process and every
descendant it can still trace through their parent process ids.

The output goes to a temporary file rather than a pipe, so a descendant that outlives the command
and still holds the output open can never keep this waiting. The command, and taskkill, get
child_environment(): no HORKOS_SECRET_ variable reaches them (horkos.secrets).
"""

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from horkos.secrets import child_environment

# subprocess defines CREATE_NEW_PROCESS_GROUP only on Windows. Its value is fixed by the Windows
# API, so it is written here for the code path that the tests run on every system.
CREATE_NEW_PROCESS_GROUP = 0x00000200
STOP_TIMEOUT_SECONDS = 30.0

Runner = Callable[..., Any]


@dataclass(frozen=True, slots=True)
class Finished:
    """How a command ended: its exit code, or None when it timed out, and all of its output.

    `output` holds standard error too, unless the command ran with `merge_stderr=False`: then
    standard error is in `errors`.
    """

    returncode: int | None
    output: bytes
    errors: bytes = b""


@dataclass(frozen=True, slots=True)
class GroupOptions:
    """The `Popen` options that start a command in a process group of its own."""

    creationflags: int = 0
    start_new_session: bool = False


def new_group_options(platform: str = sys.platform) -> GroupOptions:
    """A new process group on Windows, a new session (and so a new group) elsewhere."""
    if platform == "win32":
        return GroupOptions(creationflags=CREATE_NEW_PROCESS_GROUP)
    return GroupOptions(start_new_session=True)


def resolve_program(program: str, cwd: Path) -> str | None:
    """Find `program` the way a shell would, or return None.

    On Windows, `shutil.which` also tries each extension in PATHEXT, so `pnpm` finds the
    `pnpm.cmd` that Corepack installs, which Windows itself would not run by its bare name. A
    program named with a `/`, such as `scripts/gen.py`, is looked up from `cwd`.
    """
    if "/" in program:
        return shutil.which(str(cwd / program))
    return shutil.which(program)


def stop_tree(
    process: "subprocess.Popen[bytes]",
    platform: str = sys.platform,
    run: Runner = subprocess.run,
) -> None:
    """Stop `process` and every process it started, then reap it."""
    if platform == "win32":
        # taskkill ships with every Windows. /T takes in the descendants, /F forces them.
        # If taskkill can't run or misses the command, the kill below still stops the command.
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                env=child_environment(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
                timeout=STOP_TIMEOUT_SECONDS,
            )
        process.kill()
    else:
        _kill_group(process.pid)
    process.wait()


def _kill_group(pid: int) -> None:
    """SIGKILL every process in the group `pid` leads. A group that already ended is fine."""
    # os.killpg and SIGKILL exist only on POSIX. The check also tells the type checker so, when
    # it runs on Windows.
    if sys.platform == "win32":  # pragma: no cover - stop_tree uses taskkill on Windows
        raise OSError("process groups exist only on Linux and macOS")
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


def run_with_timeout(
    argv: Sequence[str],
    cwd: Path,
    timeout: float,
    platform: str = sys.platform,
    run: Runner = subprocess.run,
    *,
    merge_stderr: bool = True,
) -> Finished:
    """Run `argv` from `cwd`. Stop its whole process tree once `timeout` seconds have passed.

    `argv[0]` must already be resolved (see `resolve_program`). Raises `OSError` if it can't start.
    """
    group = new_group_options(platform)
    with tempfile.TemporaryFile() as log, tempfile.TemporaryFile() as error_log:
        # The program and its arguments come from the repository's own trusted config.
        process = subprocess.Popen(  # noqa: S603
            list(argv),
            cwd=cwd,
            env=child_environment(),
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT if merge_stderr else error_log,
            creationflags=group.creationflags,
            start_new_session=group.start_new_session,
        )
        try:
            returncode: int | None = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_tree(process, platform, run)
            returncode = None
        log.seek(0)
        error_log.seek(0)
        return Finished(returncode, log.read(), error_log.read())
