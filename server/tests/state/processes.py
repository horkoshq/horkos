"""Separate processes for test_two_processes.py: a lock holder, and horkos serve, each started with
sys.executable, read line by line with a timeout, and always stopped and waited for.

On Windows the OS releases a dead process's locks "depending upon available system resources",
not always by the time it has exited (source, checked 12 Dec 2026:
https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfile), so
acquire_after_kill tries for up to five seconds there. On Linux and macOS it tries once.

On Windows, a virtual environment's python.exe is a launcher: it starts the real interpreter as a
child process of its own. Popen.pid and Popen.kill() would then reach the launcher, not the process
that holds the lock. So, as multiprocessing does on Windows (Lib/multiprocessing/
popen_spawn_win32.py), sys.executable's base interpreter is started directly, told the virtual
environment through __PYVENV_LAUNCHER__. Everywhere else it's sys.executable itself.
"""

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from horkos.state import StateLock

SERVER_FOLDER = Path(__file__).resolve().parents[2]
"""Where every process starts, so it imports this checkout's tests whatever folder a test left."""
TIMEOUT = 60
"""The longest any step waits for a process, in seconds: far more than any takes."""

HOLD = """
import subprocess, sys, time
from pathlib import Path
from horkos.state import StateLock

lock = StateLock.acquire(Path(sys.argv[1]), sys.argv[2])
if sys.argv[3:] == ["--with-child"]:
    # close_fds=False passes on every inheritable descriptor: the lock's isn't one.
    sleep = [getattr(sys, "_base_executable", sys.executable), "-c", "import time; time.sleep(600)"]
    quiet = subprocess.DEVNULL  # Not our stdout: the test reads it to its end.
    child = subprocess.Popen(sleep, stdin=quiet, stdout=quiet, stderr=quiet, close_fds=False)
    print(child.pid, flush=True)
print("held", flush=True)
time.sleep(600)
"""


def python() -> tuple[list[str], dict[str, str] | None]:
    """The interpreter to start, and its environment, as the module docstring says."""
    base = str(getattr(sys, "_base_executable", sys.executable))
    if sys.platform != "win32" or os.path.normcase(base) == os.path.normcase(sys.executable):
        return [sys.executable], None
    return [base], {**os.environ, "__PYVENV_LAUNCHER__": sys.executable}


class Process:
    """A process started with the test's own interpreter. Its output goes to files, not pipes,
    as in horkos.checks.process_tree: a process it started that outlives it can never keep a
    pipe open and this waiting."""

    def __init__(self, *args: str, creationflags: int = 0) -> None:
        self._folder = Path(tempfile.mkdtemp(prefix="horkos-process-"))
        program, env = python()
        with (self._folder / "out").open("wb") as out, (self._folder / "err").open("wb") as err:
            self.popen = subprocess.Popen(  # noqa: S603 - the test's own interpreter
                [*program, *args],
                cwd=SERVER_FOLDER,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                creationflags=creationflags,
            )
        self._read = 0
        self.logged = ""
        """Its stderr, kept once it has ended and its files are gone."""
        self.name = " ".join(args[:3]) if args[0] != "-c" else f"script {args[2:]}"

    @property
    def pid(self) -> int:
        return self.popen.pid

    def errors(self) -> str:
        return (self._folder / "err").read_text(encoding="utf-8", errors="replace")

    def line(self) -> str:
        """The next line on stdout, waiting up to TIMEOUT seconds, or until the process ends."""
        deadline = time.monotonic() + TIMEOUT
        while time.monotonic() < deadline:
            ended = self.popen.poll() is not None
            text = (self._folder / "out").read_bytes()[self._read :]
            if b"\n" in text:
                line = text[: text.index(b"\n") + 1]
                self._read += len(line)
                return line.decode("utf-8").rstrip("\r\n")
            if ended:
                break
            time.sleep(0.02)
        raise AssertionError(f"no output from {self.name}; stderr: {self.errors()}")

    def kill(self) -> None:
        """Kill it hard, SIGKILL or TerminateProcess, and wait for it to end."""
        self.popen.kill()
        self.popen.wait(TIMEOUT)
        self._clean()

    def _clean(self) -> None:
        self.logged = self.errors()
        shutil.rmtree(self._folder, ignore_errors=True)

    def stop(self) -> int:
        """Stop it in order where the OS can say so (SIGTERM on POSIX), else hard. Its exit code."""
        if sys.platform == "win32":
            self.kill()
            return self.popen.returncode
        self.popen.terminate()
        try:
            self.popen.wait(TIMEOUT)
        except subprocess.TimeoutExpired:
            self.kill()
        self._clean()
        return self.popen.returncode


@contextmanager
def holding(folder: Path, purpose: str = "server", *extra: str) -> Generator[Process]:
    """A separate process holding `folder`'s lock, killed when the block ends."""
    process = Process("-c", HOLD, str(folder), purpose, *extra)
    try:
        yield process
    finally:
        if process.popen.poll() is None:
            process.kill()


def horkos(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run `python -m horkos` to the end."""
    program, env = python()
    return subprocess.run(  # noqa: S603 - the test's own interpreter
        [*program, "-m", "horkos", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=TIMEOUT,
        check=False,
    )


@contextmanager
def serving(config: Path, *args: str) -> Generator[tuple[Process, str]]:
    """`horkos serve --port 0` with `config`, and where it listens, stopped when the block ends."""
    process = Process("-m", "horkos", "serve", "--config", str(config), "--port", "0", *args)
    try:
        ready = process.line()
        assert ready.startswith("Horkos is listening on "), ready
        yield process, ready.removeprefix("Horkos is listening on ")
    finally:
        if process.popen.poll() is None:
            process.stop()


def acquire_after_kill(folder: Path, purpose: str) -> StateLock:
    """StateLock.acquire right after its holder was killed: at once on POSIX, within five
    seconds on Windows, as the module docstring says."""
    deadline = time.monotonic() + (5 if sys.platform == "win32" else 0)
    while True:
        try:
            return StateLock.acquire(folder, purpose)
        except Exception:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)


def kill_pid(pid: int) -> None:
    """Kill a process this test didn't start itself, by its pid, if it's still running."""
    with contextlib.suppress(OSError):
        os.kill(pid, signal.SIGTERM if sys.platform == "win32" else signal.SIGKILL)


def alive(pid: int) -> bool:
    """Whether the process `pid` still runs (POSIX), or True where that can't be asked."""
    if sys.platform == "win32":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True
