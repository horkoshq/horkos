"""The texts `horkos check terms` scans, gathered from the working tree or from git's history.

Every text is read as bytes and decoded as UTF-8 with replacement, so the scan behaves the same on
Linux, macOS and Windows whatever the file's encoding or line endings. Binary files and blobs, as
the line check judges them, are skipped. Git always runs with a list of arguments, and the few
processes each mode needs read everything in bulk: one `git cat-file --batch` reads every blob.
"""

import subprocess
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

from horkos.checks.files import CheckError, UsageError, list_files, run_git
from horkos.checks.lines import is_binary
from horkos.output import JsonValue
from horkos.secrets import child_environment

SHA_SHOWN = 9
# Seconds `git cat-file --batch` may take to read every blob, for the largest history.
BATCH_TIMEOUT_SECONDS = 600

# The kinds of text, as the summary counts them: singular and plural.
KINDS: Mapping[str, tuple[str, str]] = {
    "file": ("file", "files"),
    "path": ("file name", "file names"),
    "blob": ("blob", "blobs"),
    "message": ("commit message", "commit messages"),
    "identity": ("author or committer", "authors and committers"),
    "branch": ("branch name", "branch names"),
    "ref": ("ref name", "ref names"),
    "name": ("name", "names"),
    "stdin": ("text on standard input", "texts on standard input"),
}


@dataclass(frozen=True, slots=True)
class Text:
    """One text to scan: its kind, where it came from as shown in a match, and its content."""

    kind: str
    source: str
    content: str
    data: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue])


def decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def _short(sha: str) -> str:
    return sha[:SHA_SHOWN]


def current_branch(root: Path) -> str | None:
    """The current branch's short name, or None on a detached HEAD."""
    try:
        output = run_git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    except CheckError:
        return None
    return decode(output).strip() or None


def working_tree(root: Path) -> Iterator[Text]:
    """Every tracked and untracked file that isn't ignored, its name, and the current branch."""
    for path in list_files(root):
        yield Text("path", path, path, {"path": path})
        data = (root / path).read_bytes()
        if not is_binary(data):
            yield Text("file", path, decode(data), {"path": path})
    branch = current_branch(root)
    if branch is not None:
        yield Text("branch", "branch name", branch, {"branch": branch})


def names(values: Iterable[str]) -> Iterator[Text]:
    """Names given with `--name`, such as the branch being pushed, each once."""
    for value in dict.fromkeys(values):
        yield Text("name", "name", value, {"name": value})


def stdin_text(data: bytes) -> Text:
    return Text("stdin", "stdin", decode(data))


def range_revisions(root: Path, spec: str) -> list[str]:
    """Check `<from>..<to>`, or a lone `<to>` for every commit it reaches, and return it."""
    fix = (
        "give --range <from>..<to>, such as origin/main..HEAD, or one commit for its whole history."
    )
    parts = spec.split("..")
    if spec.startswith("-") or "..." in spec or len(parts) > 2 or not all(parts):
        raise UsageError(f"--range is not <from>..<to>: {spec}", fix)
    for revision in parts:
        try:
            run_git(root, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}")
        except CheckError as error:
            raise UsageError(
                f"--range names something that isn't a commit: {revision}", fix
            ) from error
    return [spec]


def blobs(root: Path, revisions: list[str]) -> Iterator[Text]:
    """Every blob the revisions reach, read once each: for `A..B`, those B has and A doesn't.

    `git rev-list --objects A..B` lists what someone who has A needs to fetch B, so a term added
    and removed again inside a range is still found. Each blob is shown at the first path git
    names for it.
    """
    listing = run_git(root, "rev-list", "--objects", "--filter=object:type=blob", *revisions, "--")
    paths: dict[str, str] = {}
    for line in decode(listing).splitlines():
        sha, _, path = line.partition(" ")
        if path:
            paths.setdefault(sha, path)
    if not paths:
        return
    for sha, data in _read_blobs(root, list(paths)):
        if not is_binary(data):
            path = paths[sha]
            source = f"{path}@{_short(sha)}"
            yield Text("blob", source, decode(data), {"path": path, "blob": sha})


def _read_blobs(root: Path, shas: list[str]) -> Iterator[tuple[str, bytes]]:
    # The ids go in through a file, so git's input and output never block each other.
    with tempfile.TemporaryFile() as ids:
        ids.write("".join(f"{sha}\n" for sha in shas).encode())
        ids.seek(0)
        with subprocess.Popen(
            ["git", "cat-file", "--batch"],  # noqa: S607
            cwd=root,
            env=child_environment(),
            stdin=ids,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as process:
            try:
                assert process.stdout is not None  # noqa: S101 - stdout is PIPE above.
                yield from _parse_batch(process.stdout)
                process.wait(timeout=BATCH_TIMEOUT_SECONDS)
            finally:
                if process.poll() is None:
                    process.kill()
    if process.returncode != 0:
        raise CheckError(
            f"git cat-file --batch failed with exit code {process.returncode}",
            code="check.git-failed",
        )


def _parse_batch(stream: IO[bytes]) -> Iterator[tuple[str, bytes]]:
    """Parse `git cat-file --batch`: `<sha> <type> <size>`, the content, then a newline."""
    while header := stream.readline():
        fields = header.split()
        if len(fields) != 3:
            continue  # `<sha> missing`: an object a partial clone never fetched.
        sha, kind, size = fields
        data = stream.read(int(size))
        stream.read(1)
        if kind == b"blob":
            yield sha.decode(), data


def commits(root: Path, revisions: list[str]) -> Iterator[Text]:
    """Every commit's message, and its author's and committer's name and email."""
    output = run_git(root, "log", "-z", "--format=%H%n%an <%ae>%n%cn <%ce>%n%B", *revisions, "--")
    for record in decode(output).split("\0"):
        if not record.strip():
            continue
        sha, author, committer, message = (record.lstrip("\n").split("\n", 3) + [""] * 3)[:4]
        short = _short(sha)
        yield Text("message", f"commit {short} message", message, {"commit": sha})
        yield Text("identity", f"commit {short} author", author, {"commit": sha, "role": "author"})
        if committer != author:
            data: dict[str, JsonValue] = {"commit": sha, "role": "committer"}
            yield Text("identity", f"commit {short} committer", committer, data)


def changed_paths(root: Path, revisions: list[str]) -> Iterator[Text]:
    """Every path a commit in the revisions adds, changes or removes, once each."""
    output = run_git(root, "log", "-z", "--format=", "--name-only", *revisions, "--")
    seen: set[str] = set()
    for item in decode(output).split("\0"):
        path = item.strip("\n")
        if path and path not in seen:
            seen.add(path)
            yield Text("path", path, path, {"path": path})


def ref_names(root: Path) -> Iterator[Text]:
    """Every ref's full name: branches, tags, remote-tracking branches, notes and the stash."""
    output = run_git(root, "for-each-ref", "--format=%(refname)")
    for ref in decode(output).splitlines():
        yield Text("ref", "ref name", ref, {"ref": ref})


def range_texts(root: Path, spec: str) -> Iterator[Text]:
    """What a push of the range publishes: its blobs, paths, messages, authors and committers."""
    revisions = range_revisions(root, spec)
    yield from changed_paths(root, revisions)
    yield from blobs(root, revisions)
    yield from commits(root, revisions)


def history_texts(root: Path) -> Iterator[Text]:
    """Everything every ref reaches, and every ref's name, for the sweep before a release."""
    yield from changed_paths(root, ["--all"])
    yield from blobs(root, ["--all"])
    yield from commits(root, ["--all"])
    yield from ref_names(root)
