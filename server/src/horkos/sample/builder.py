"""SampleRepo: a readable, step-by-step API over git and the fake clock.

Each method is one plain step of a project's life: write a file, commit it, branch, rebase,
amend, tag. Each step that writes a commit or a tag takes its date from the clock and its people
from the caller, and every git command goes through the isolated runner. The story in history.py
is written with it, and later work extends the repo through it, never by calling git directly:

    with SampleRepo.create(folder) as repo:
        repo.write("README.md", "# Acme Platform\\n")
        repo.commit(DANA, "Start Acme Platform")
        repo.tag("v0.1.0", "Acme Platform 0.1.0", by=DANA)
"""

import tempfile
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from horkos.git_tool import GitToolError, find_git
from horkos.output import ExitCode
from horkos.sample.clock import Clock
from horkos.sample.errors import SampleError
from horkos.sample.git import Git, Isolation
from horkos.sample.manifest import Manifest, Situation, read_manifest
from horkos.sample.people import Person, identity
from horkos.sample.signing import (
    ALLOWED_SIGNERS,
    allowed_signers,
    find_ssh_keygen,
    install_key,
    signing_config,
)

INITIAL_BRANCH = "main"


@contextmanager
def _runner(folder: Path) -> Generator[Git]:
    """A Git for `folder`, with a private folder for HOME, temp files and the key copy, deleted
    when the block ends."""
    try:
        program = find_git()
    except GitToolError as error:
        raise SampleError(error.what, error.fix) from error
    ssh_keygen = find_ssh_keygen(program)
    with tempfile.TemporaryDirectory(prefix="horkos-sample-") as private:
        isolation = Isolation(Path(private))
        isolation.make()
        key = install_key(isolation.root)
        yield Git(folder, isolation, program, signing_config(key, ssh_keygen))


def _check_empty(folder: Path) -> None:
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        what = "a file" if not folder.is_dir() else "a folder that is not empty"
        raise SampleError(
            f"{folder} is {what}: the sample repo is built only into a new or empty folder",
            ("name a folder that doesn't exist yet, or an empty one",),
            ExitCode.USAGE,
        )


class SampleRepo:
    """A sample repository, built or changed one step at a time. Open one with `create` or
    `open`, which are context managers: the runner's private folder lives as long as the block."""

    def __init__(self, git: Git, clock: Clock) -> None:
        self.git = git
        self.clock = clock
        self._executable: set[str] = set()
        self._new_files = False

    @classmethod
    @contextmanager
    def create(cls, folder: Path) -> Generator["SampleRepo"]:
        """A new, empty repository in `folder`, which must not exist or be empty. It trusts the
        test key in its own .git/allowed_signers, and nowhere else."""
        _check_empty(folder)
        with _runner(folder) as git:
            folder.mkdir(parents=True, exist_ok=True)
            # sha1, from main, and an empty template folder: no hooks or info/exclude copied
            # from the system's templates.
            empty_template = f"--template={git.isolation.empty}"
            branch = f"--initial-branch={INITIAL_BRANCH}"
            git.run("init", "--quiet", branch, "--object-format=sha1", empty_template)
            (folder / ALLOWED_SIGNERS).write_bytes(allowed_signers().encode())
            git.run("config", "gpg.ssh.allowedSignersFile", ALLOWED_SIGNERS)
            yield cls(git, Clock())

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Generator["SampleRepo"]:
        """The repository already in `folder`, such as a copy of a built one. Its clock carries
        on one step after the newest commit or tag date in it."""
        with _runner(folder) as git:
            dates = git.output("for-each-ref", "--format=%(creatordate:unix)").split()
            yield cls(git, Clock.after(max(map(int, dates))) if dates else Clock())

    @property
    def folder(self) -> Path:
        return self.git.folder

    def sha(self, revision: str) -> str:
        """The full SHA `revision` names, such as a branch, a tag or `HEAD~1`."""
        return self.git.output("rev-parse", "--verify", "--end-of-options", revision)

    def file_at(self, revision: str, path: str) -> str:
        """The text of the file at `path` in `revision`, such as main's copy of a file."""
        return self.git.run("show", f"{revision}:{path}").stdout

    def write(self, path: str, content: str | bytes, *, executable: bool = False) -> None:
        """Write a file, as UTF-8 text or as bytes, for the next commit.

        `executable` gives it mode 100755 in that commit. The builder's git ignores the bits on
        disk (core.fileMode is off), so the umask can't change a mode; they are set as well
        only so that the user's own git, which may honour them, sees a clean work tree.
        """
        file = self.folder / path
        self._new_files = self._new_files or not file.exists()
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content.encode() if isinstance(content, str) else content)
        if executable:
            file.chmod(0o755)
            self._executable.add(path)

    def edit(self, path: str, old: str, new: str) -> None:
        """Replace the one place `old` is in a text file with `new`, for the next commit."""
        text = (self.folder / path).read_bytes().decode()
        if text.count(old) != 1:
            raise SampleError(f"{old!r} is in {path} {text.count(old)} times, not once")
        self.write(path, text.replace(old, new))

    def delete(self, path: str) -> None:
        """Delete a file, for the next commit."""
        (self.folder / path).unlink()

    def commit(self, author: Person, message: str, *, signed: bool = False) -> None:
        """Commit every change since the last commit, by `author`, signed with the test key
        when `signed` is set.

        `commit --all` takes every edit and deletion; new files need a `git add` first. Each git
        command costs a process, which is slow on Windows, so the add runs only when needed.
        """
        if self._new_files:
            self.git.run("add", "--all")
            self._new_files = False
        if self._executable:
            self.git.run("update-index", "--chmod=+x", "--", *sorted(self._executable))
            self._executable.clear()
        sign = ("-S",) if signed else ()
        env = identity(author, self.clock.next())
        self.git.run("commit", "--quiet", "--all", *sign, "-m", message, env=env)

    def branch(self, name: str, start: str) -> None:
        """Create the branch `name` at `start` and switch to it."""
        self.git.run("switch", "--quiet", "--create", name, start)

    def switch(self, name: str) -> None:
        """Switch to the branch `name`."""
        self.git.run("switch", "--quiet", name)

    def rebase_onto(
        self, onto: str, *, by: Person, resolve: Mapping[str, str] | None = None
    ) -> None:
        """Rebase the current branch onto `onto`, as `by`. The rebased commits keep their
        authors and author dates and share one new committer date, as in a real rebase.

        `resolve` gives the resolved content of each conflicted file: the rebase must stop on a
        conflict, and those files settle it. Without it, the rebase must apply cleanly.
        """
        env = identity(by, self.clock.next())
        result = self.git.run("rebase", "--quiet", onto, env=env, check=resolve is None)
        if resolve is None:
            return
        if result.returncode == 0:
            raise SampleError(f"rebasing onto {onto} was meant to conflict, and applied cleanly")
        for path, content in resolve.items():
            self.write(path, content)
        self.git.run("add", "--", *resolve)
        self.git.run("rebase", "--continue", env=env)

    def cherry_pick(self, commit: str, *, by: Person) -> None:
        """Apply `commit` on the current branch, as `by`, keeping its author and author date."""
        self.git.run("cherry-pick", commit, env=identity(by, self.clock.next()))

    def amend_message(self, message: str, *, by: Person) -> None:
        """Give the current commit a new message and nothing else, as `by`: same tree, same
        author and author date, a new committer date."""
        env = identity(by, self.clock.next())
        self.git.run("commit", "--quiet", "--amend", "--only", "-m", message, env=env)

    def tag(self, name: str, message: str, *, by: Person) -> None:
        """Tag the current commit with an annotated tag, whose tagger is `by` at the clock's
        time. A tag object hashes its tagger and date like a commit does."""
        self.git.run("tag", "--annotate", name, "-m", message, env=identity(by, self.clock.next()))

    def manifest(self, situations: Sequence[Situation]) -> Manifest:
        """The repository's refs, branch trees and `situations`, as a Manifest."""
        return read_manifest(self.git, situations)
