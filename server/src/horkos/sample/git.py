"""The isolated git runner: every git command the sample repo runs goes through `Git.run`.

A commit's SHA is a hash of everything in it: the tree, the parents, both names, emails and dates,
the message and any signature. The tree's SHA in turn hashes every file's bytes and mode. So the
sample repo is the same on every machine only if nothing about the machine reaches git: not the
user's config, not the system's, not the locale, the time zone, the umask or the line endings.

`Git` runs git with an environment built from nothing: only the variables below, each with the
reason it is there, and a fixed set of config values passed through GIT_CONFIG_COUNT. It never
runs a shell: every command is a list of arguments. The git version is checked once, against
the version SSH signing needs.

Sources, checked 12 Dec 2026 against git 2.56 and its manual pages:
- git(1), ENVIRONMENT VARIABLES: GIT_CONFIG_NOSYSTEM, GIT_CONFIG_GLOBAL, GIT_CONFIG_SYSTEM, and the
  GIT_AUTHOR_* and GIT_COMMITTER_* identities. https://git-scm.com/docs/git#_environment_variables
- git-config(1): GIT_CONFIG_COUNT, GIT_CONFIG_KEY_<n> and GIT_CONFIG_VALUE_<n>, and core.autocrlf,
  core.eol, core.fileMode, core.hooksPath, core.logAllRefUpdates, gc.auto, maintenance.auto,
  status.showUntrackedFiles, commit.gpgSign and tag.gpgSign. https://git-scm.com/docs/git-config
- Git for Windows' installer writes core.autocrlf=true to its system config by default:
  https://github.com/git-for-windows/build-extra/blob/main/installer/install.iss
- SSH signing arrived in git 2.34.0: Documentation/RelNotes/2.34.0.adoc in
  https://github.com/git/git
"""

import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from horkos.sample.errors import SampleError
from horkos.secrets import child_environment

MINIMUM_GIT = (2, 34, 0)
"""The oldest git that can sign commits with SSH keys (gpg.format=ssh)."""

INSTALL_GIT = (
    "Linux: install git 2.34 or later from your distribution, such as: sudo apt install git",
    "macOS: brew install git, or xcode-select --install",
    "Windows: winget install --id Git.Git",
)

# Every git command gets these, whatever the machine's own config says. Each line says what would
# change without it.
FIXED_CONFIG: Mapping[str, str] = {
    # Git for Windows turns autocrlf on system-wide, which would store CRLF in text blobs written
    # on Windows and change every blob's hash.
    "core.autocrlf": "false",
    # Text files keep LF in the working tree on every system, so what the builder writes is what
    # git stores, and a rebase that rewrites a file writes the same bytes.
    "core.eol": "lf",
    # The executable bit on disk depends on the umask and is absent on Windows. With fileMode
    # off, a file's mode in a commit comes only from `git update-index --chmod`.
    "core.fileMode": "false",
    # Every new repository starts on main, whatever init.defaultBranch the machine sets.
    "init.defaultBranch": "main",
    # Signing is asked for step by step: a machine's commit.gpgSign or tag.gpgSign would sign
    # every commit or tag with the user's own key, or fail without one.
    "commit.gpgSign": "false",
    "tag.gpgSign": "false",
    "tag.forceSignAnnotated": "false",
    # No automatic gc or maintenance: a detached gc could still hold files when the folder is
    # copied or deleted, which Windows refuses.
    "gc.auto": "0",
    "maintenance.auto": "false",
    # Speed only, no hash depends on these: each file git creates costs milliseconds on Windows.
    # No reflogs (two appends per commit and switch), and no scan for untracked files when a
    # commit checks there is something to commit.
    "core.logAllRefUpdates": "false",
    "status.showUntrackedFiles": "no",
}


@dataclass(frozen=True, slots=True)
class Isolation:
    """The private folders a runner points git at, so that nothing of the user's is read.

    `home` is HOME: git would read ~/.gitconfig and ~/.config/git/attributes from it, and a
    global attributes file could change how line endings are stored. `empty` is an empty folder
    used as the hooks path and the init template, so no hook runs and nothing is copied into
    .git from the system's templates. `empty_config` is an empty file read as the global and
    system config. `temp` holds git's temporary files, such as the buffer it signs.
    """

    root: Path

    @property
    def home(self) -> Path:
        return self.root / "home"

    @property
    def empty(self) -> Path:
        return self.root / "empty"

    @property
    def empty_config(self) -> Path:
        return self.root / "empty.gitconfig"

    @property
    def temp(self) -> Path:
        return self.root / "tmp"

    def make(self) -> None:
        """Create the folders and the empty config file."""
        for folder in (self.home, self.empty, self.temp):
            folder.mkdir(parents=True, exist_ok=True)
        self.empty_config.write_bytes(b"")


def environment(isolation: Isolation, config: Mapping[str, str]) -> dict[str, str]:
    """The whole environment git runs with: nothing is inherited but PATH and SYSTEMROOT."""
    env = {
        # git finds its own helpers next to itself; PATH is kept for the dynamic loader and for
        # programs git starts. Nothing else of the caller's environment is passed on: a GIT_DIR
        # or GIT_INDEX_FILE left by a git hook that runs the tests would redirect every command.
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(isolation.home),
        # $XDG_CONFIG_HOME/git/config and .../git/attributes are read like ~/.gitconfig.
        "XDG_CONFIG_HOME": str(isolation.home),
        # /etc/gitconfig, or Git for Windows' etc/gitconfig with core.autocrlf=true.
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_SYSTEM": str(isolation.empty_config),
        "GIT_CONFIG_GLOBAL": str(isolation.empty_config),
        # Messages in English, so errors read the same everywhere; dates are given in UTC
        # anyway, so TZ only keeps any date git prints in the same zone.
        "LC_ALL": "C",
        "LANG": "C",
        "TZ": "UTC",
        # git writes the buffer it signs, and ssh-keygen its signature, into the temp folder.
        "TMPDIR": str(isolation.temp),
        "TMP": str(isolation.temp),
        "TEMP": str(isolation.temp),
        # git treats ":" as an editor that leaves the message as it is, without running anything:
        # rebase --continue keeps the original message. Nothing ever asks for a password.
        "GIT_EDITOR": ":",
        "GIT_TERMINAL_PROMPT": "0",
    }
    # Windows programs, git and ssh-keygen among them, need SYSTEMROOT to start.
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    settings = {**FIXED_CONFIG, "core.hooksPath": str(isolation.empty), **config}
    env["GIT_CONFIG_COUNT"] = str(len(settings))
    for index, (key, value) in enumerate(settings.items()):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def parse_version(text: str) -> tuple[int, int, int]:
    """The version in `git --version` output: `git version 2.47.1.windows.1` is (2, 47, 1)."""
    found = re.match(r"git version (\d+)\.(\d+)(?:\.(\d+))?", text.strip())
    if found is None:
        raise SampleError(f"can't read the git version from {text.strip()!r}", INSTALL_GIT)
    major, minor, patch = found.groups(default="0")
    return int(major), int(minor), int(patch)


def check_version(text: str) -> None:
    """Raise a SampleError if the `git --version` output names a git older than MINIMUM_GIT."""
    version = parse_version(text)
    if version < MINIMUM_GIT:
        have = ".".join(map(str, version))
        need = ".".join(map(str, MINIMUM_GIT[:2]))
        raise SampleError(
            f"git {have} is too old: the sample repo needs git {need} or later, to sign commits "
            "with SSH keys",
            INSTALL_GIT,
        )


LAUNCHED_GIT_FOLDERS = ("mingw64", "clangarm64", "mingw32")
"""Where Git for Windows keeps the real git.exe, for x64, arm64 and 32-bit installs."""


def skip_launcher(program: str) -> str:
    """The git that `program` starts, when it is Git for Windows' launcher; else `program`.

    On Windows, the git on PATH is usually the launcher in Git\\cmd or Git\\bin, which starts
    Git\\mingw64\\bin\\git.exe: two processes for every command, and starting a process is
    slow on Windows. Running the real one directly halves that. It finds its DLLs beside it, and
    the only program it starts here, ssh-keygen, is named by its full path.
    """
    git_root = Path(program).resolve().parent.parent
    for folder in LAUNCHED_GIT_FOLDERS:
        real = git_root / folder / "bin" / Path(program).name
        if real.is_file():
            return str(real)
    return program


@cache
def find_git() -> str:
    """The git program's full path, checked once to be new enough. Raises SampleError."""
    found = shutil.which("git")
    if found is None:
        raise SampleError("git is not installed, or not on PATH", INSTALL_GIT)
    program = skip_launcher(found)
    result = subprocess.run(  # noqa: S603  A list of arguments, no shell.
        [program, "--version"], env=child_environment(), capture_output=True, text=True, check=False
    )
    check_version(result.stdout)
    return program


@dataclass(frozen=True, slots=True)
class Git:
    """Runs git in `folder`, isolated as the module docstring says."""

    folder: Path
    isolation: Isolation
    program: str = field(default_factory=find_git)
    config: Mapping[str, str] = field(default_factory=dict[str, str])

    def run(
        self, *args: str, env: Mapping[str, str] | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Run `git <args>` in the folder, with `env` added to the isolated environment.

        Raises a SampleError with git's output when it fails and `check` is set.
        """
        full_env = environment(self.isolation, self.config) | dict(env or {})
        result = subprocess.run(  # noqa: S603  A list of arguments, no shell.
            [self.program, *args],
            cwd=self.folder,
            env=child_environment(full_env, base={}),  # Built from nothing, as above.
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        if check and result.returncode != 0:
            output = (result.stderr or result.stdout).strip()
            raise SampleError(
                f"git {' '.join(args)} failed with exit code {result.returncode}: {output}",
                ("this is a bug in the sample repo's story or builder: please report it",),
            )
        return result

    def output(self, *args: str, env: Mapping[str, str] | None = None) -> str:
        """Run `git <args>` and return its standard output, without the final line break."""
        return self.run(*args, env=env).stdout.removesuffix("\n")
