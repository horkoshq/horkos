"""Prove, end to end on the system it runs on, what the repository's tooling promises.

The Tooling job in .github/workflows/ci.yml runs it on Linux, macOS, Windows x64 and Windows
arm64, one step per check. Anyone can run it the same way, from a clean checkout:

    uv run --no-project python scripts/ci/prove_tooling.py just       # just matches .just-version
    uv run --no-project python scripts/ci/prove_tooling.py hooks      # real commits and pushes
    uv run --no-project python scripts/ci/prove_tooling.py generated  # check-generated, clean
    uv run --no-project python scripts/ci/prove_tooling.py timeout    # a timeout stops a tree

`hooks` works in a temporary clone checked out with core.autocrlf=true, so it also proves that
design/ stays byte for byte. There it installs the hooks with `just hooks-install`, then proves
that the commit-msg hooks reject a commit and pass a signed-off one, and that the pre-push hook
blocks a push holding a private term and lets it through with no list set. The term and its list
are invented here. `timeout` runs `horkos check generated` on a command that starts a child,
which keeps writing, and checks that neither outlives the timeout.

Standard library only. Every program runs with a list of arguments, never through a shell.
"""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
STEP_TIMEOUT = 900
# Built here, so that only the proof file holds the term, not this script.
TERM = "-".join(("quillfeather", "7d31"))
PROOF_FILE = "tooling-proof.txt"
TREE_TIMEOUT = 5


class ProofError(Exception):
    """A promise the tooling did not keep."""


def run(
    argv: Sequence[str], cwd: Path, env: Mapping[str, str] | None = None, *, expect: int | None = 0
) -> subprocess.CompletedProcess[str]:
    """Run `argv`, show its output, and fail unless it exits with `expect` (None: any non-zero)."""
    program = shutil.which(argv[0])
    if program is None:
        raise ProofError(f"{argv[0]} is not installed or not on PATH")
    print(f"$ {shlex.join(argv)}", flush=True)
    completed = subprocess.run(  # noqa: S603
        [program, *argv[1:]],
        cwd=cwd,
        env=dict(env if env is not None else os.environ),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=STEP_TIMEOUT,
        check=False,
    )
    print(completed.stdout + completed.stderr, flush=True)
    kept = completed.returncode != 0 if expect is None else completed.returncode == expect
    if not kept:
        wanted = "a non-zero exit code" if expect is None else f"exit code {expect}"
        raise ProofError(f"{shlex.join(argv)} exited with {completed.returncode}, not {wanted}")
    return completed


def write(path: Path, text: str) -> None:
    """Write `text` as UTF-8 with LF line endings: write_text would write CRLF on Windows."""
    path.write_bytes(text.encode())


def git(cwd: Path, *args: str, env: Mapping[str, str] | None = None) -> str:
    return run(["git", *args], cwd, env).stdout.strip()


def prove_just() -> None:
    """just on PATH is the version in .just-version, installed by scripts/install-just.py."""
    version = (ROOT / ".just-version").read_text(encoding="utf-8").strip()
    output = run(["just", "--version"], ROOT).stdout.strip()
    if output != f"just {version}":
        raise ProofError(f"just --version printed {output!r}, not 'just {version}'")
    print(f"just {version} is on PATH at {shutil.which('just')}")


def isolated_env(home: Path) -> dict[str, str]:
    """The environment without any git config, term list or virtual environment of the caller."""
    variable = terms_variable()
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") and key not in (variable, "VIRTUAL_ENV")
    }
    config = home / "gitconfig"
    config.write_bytes(b"")
    env |= {"GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
    return env


def terms_variable() -> str:
    with (ROOT / ".horkos" / "terms.toml").open("rb") as handle:
        return str(tomllib.load(handle)["list"]["environment-variable"])


def failed_by(completed: subprocess.CompletedProcess[str], hook: str) -> None:
    """Fail unless pre-commit's line for the hook named `hook` says Failed."""
    lines = (completed.stdout + completed.stderr).splitlines()
    if not any(line.startswith(hook) and line.endswith("Failed") for line in lines):
        raise ProofError(f"the {hook} hook was not what stopped it")


def prove_hooks() -> None:
    with tempfile.TemporaryDirectory(prefix="horkos-tooling-") as temp:
        work = Path(temp)
        env = isolated_env(work)
        clone = work / "clone"
        git(work, "clone", "--quiet", "-c", "core.autocrlf=true", str(ROOT), str(clone), env=env)
        for key, value in (
            ("user.name", "Tooling Proof"),
            ("user.email", "tooling-proof@example.invalid"),
            ("commit.gpgsign", "false"),
        ):
            git(clone, "config", key, value, env=env)
        git(clone, "switch", "--quiet", "--create", "tooling-proof", env=env)
        print("design/ in a clone checked out with core.autocrlf=true:")
        run(["just", "check-hashes"], clone, env)
        run(["just", "hooks-install"], clone, env)

        write(clone / PROOF_FILE, f"An invented term, {TERM}, for the push.\n")
        git(clone, "add", PROOF_FILE, env=env)
        before = git(clone, "rev-parse", "HEAD", env=env)
        rejected = run(["git", "commit", "-m", "Added the proof file"], clone, env, expect=None)
        for hook in ("check commit message", "check commit title"):
            failed_by(rejected, hook)
        if git(clone, "rev-parse", "HEAD", env=env) != before:
            raise ProofError("a commit the hooks rejected was made")
        print("The commit-msg hooks rejected an unsigned, non-Conventional commit.")

        run(["git", "commit", "-s", "-m", "test: add the tooling proof file"], clone, env)
        if git(clone, "rev-parse", "HEAD", env=env) == before:
            raise ProofError("the signed-off commit was not made")
        print("The commit-msg hooks passed a signed-off, Conventional commit.")

        remote = work / "remote.git"
        git(work, "init", "--quiet", "--bare", str(remote), env=env)
        # CI checks out one commit, so the clone is shallow, and a push from it needs this.
        git(remote, "config", "receive.shallowUpdate", "true", env=env)
        git(clone, "remote", "add", "proof", str(remote), env=env)
        terms = work / "terms.txt"
        write(terms, f"# Invented for this proof.\n{TERM}\n")
        push = ["git", "push", "proof", "tooling-proof"]
        blocked = run(push, clone, env | {terms_variable(): str(terms)}, expect=None)
        failed_by(blocked, "check for private terms")
        if git(remote, "for-each-ref", env=env):
            raise ProofError("the pre-push hook let a push with a private term through")
        print("The pre-push hook blocked a push that holds a private term.")

        run(push, clone, env)
        pushed = git(remote, "rev-parse", "refs/heads/tooling-proof", env=env)
        if pushed != git(clone, "rev-parse", "HEAD", env=env):
            raise ProofError("the push without a list did not reach the remote")
        print("With no list set, the same push went through.")


def prove_generated() -> None:
    """`just check-generated` passes on a clean checkout and leaves the working tree unchanged."""
    status = ["status", "--porcelain", "--untracked-files=all"]
    if git(ROOT, *status):
        raise ProofError("the working tree is not clean, so the proof would mean nothing")
    run(["just", "check-generated"], ROOT)
    changed = git(ROOT, *status)
    if changed:
        run(["git", "diff", "--stat"], ROOT)
        raise ProofError(f"check-generated changed the working tree:\n{changed}")
    print("check-generated passed and left the working tree as it was.")


def tree(pid_file: Path, beat_file: Path) -> None:
    """The command under the timeout: record its pid, start a child that beats, then wait."""
    child = subprocess.Popen(  # noqa: S603
        [sys.executable, __file__, "beat", str(pid_file), str(beat_file)]
    )
    with pid_file.open("a", encoding="utf-8") as handle:
        handle.write(f"{os.getpid()}\n{child.pid}\n")
    time.sleep(120)


def beat(_pid_file: Path, beat_file: Path) -> None:
    """The child: add a byte to `beat_file` every 50 ms, for at most five minutes."""
    for _ in range(6000):
        with beat_file.open("ab") as handle:
            handle.write(b".")
        time.sleep(0.05)


def alive(pid: int) -> bool:
    """Whether process `pid` still runs. A zombie, which only waits to be reaped, does not."""
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32")
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        try:
            return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and (
                code.value == 259  # STILL_ACTIVE
            )
        finally:
            kernel32.CloseHandle(handle)
    state = subprocess.run(  # noqa: S603
        ["ps", "-o", "stat=", "-p", str(pid)],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    ).stdout.strip()
    return bool(state) and not state.startswith("Z")


def prove_timeout() -> None:
    with tempfile.TemporaryDirectory(prefix="horkos-timeout-") as temp:
        repo = Path(temp)
        env = isolated_env(repo)
        pids, beats = repo / "pids.txt", repo / "beat.txt"
        # The command runs from the repository's root, so it names its files relative to it.
        program = [Path(path).as_posix() for path in (sys.executable, __file__)]
        command = shlex.join([*program, "tree", pids.name, beats.name])
        (repo / ".horkos").mkdir()
        write(repo / ".horkos" / "generated.txt", f"tree.lock | {command}\n")
        write(repo / "tree.lock", "generated\n")
        git(repo, "init", "--quiet", env=env)
        git(repo, "add", "--all", env=env)
        identity = ["-c", "user.name=Proof", "-c", "user.email=proof@example.invalid"]
        git(repo, *identity, "commit", "--quiet", "--no-verify", "-m", "test: a tree", env=env)
        horkos = ["uv", "run", "--project", str(ROOT / "server"), "--locked", "horkos"]
        timeout = ["check", "generated", "--timeout", str(TREE_TIMEOUT)]
        result = run([*horkos, *timeout], repo, env, expect=None)
        if f"timed out after {TREE_TIMEOUT}s" not in result.stdout + result.stderr:
            raise ProofError("check generated did not report the timeout")
        started = [int(line) for line in pids.read_text(encoding="utf-8").split()]
        if len(started) != 2 or not beats.exists():
            raise ProofError("the process tree never started, so the proof means nothing")
        deadline = time.monotonic() + 15
        while (survivors := [pid for pid in started if alive(pid)]) and time.monotonic() < deadline:
            time.sleep(0.5)
        size = beats.stat().st_size
        time.sleep(1)
        if survivors or beats.stat().st_size != size:
            stop(survivors)
            raise ProofError(f"processes {survivors} outlived the timeout")
        print(f"The timeout stopped the command and its child (pids {started[0]}, {started[1]}).")


def stop(pids: Sequence[int]) -> None:
    for pid in pids:
        if sys.platform == "win32":
            taskkill = ["taskkill", "/F", "/PID", str(pid)]
            subprocess.run(taskkill, check=False, timeout=30)  # noqa: S603
        else:
            os.kill(pid, signal.SIGKILL)


PROOFS: dict[str, Callable[[], None]] = {
    "just": prove_just,
    "hooks": prove_hooks,
    "generated": prove_generated,
    "timeout": prove_timeout,
}


def main(argv: list[str]) -> int:
    if argv[:1] in (["tree"], ["beat"]):
        # The process tree that `timeout` runs, from the temporary repository's root.
        (tree if argv[0] == "tree" else beat)(Path(argv[1]).resolve(), Path(argv[2]).resolve())
        return 0
    parser = argparse.ArgumentParser(prog="prove_tooling.py", description=__doc__.split("\n")[0])
    parser.add_argument("proof", choices=list(PROOFS), help="what to prove")
    args = parser.parse_args(argv)
    try:
        PROOFS[args.proof]()
    except (ProofError, subprocess.TimeoutExpired) as error:
        print(f"prove_tooling.py {args.proof}: {error}", file=sys.stderr)
        return 1
    print(f"prove_tooling.py {args.proof}: proved.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
