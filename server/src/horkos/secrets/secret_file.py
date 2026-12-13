"""HORKOS_SECRET_<NAME>_FILE: a secret in a file, as Docker, Compose and Kubernetes mount them.

The leak it prevents: a secret file other users on the machine can read. On Linux and macOS
the file must be a regular file that no one but its owner can read or write, 0600 or 0400,
after following any symlink: Kubernetes mounts each key as a symlink into a timestamped folder.
Anything else is refused, never skipped, with the fix. The common mounts default to readable by
everyone (Docker and Compose 0444, Kubernetes 0644), so the fix names the mode setting for each.
A Compose secret from a file is a bind mount that keeps the host file's mode: chmod 600 it there.

On Windows, os.stat's mode says only whether a file is read-only, and the standard library
can't read an ACL, so the check there is the file's kind and size; the file's folder must keep
it private (docs/reference/secrets.md). One trailing newline (LF or CRLF) is stripped;
everything else is the value. Over 8 KiB, empty or not UTF-8 is refused.

Sources, checked 13 Dec 2026: https://docs.docker.com/reference/compose-file/container-spec/
(secrets: "The default value is world-readable permissions (mode 0444)", and uid, gid and mode
"are silently ignored" for a file source); https://docs.docker.com/engine/swarm/secrets/;
https://kubernetes.io/docs/tasks/inject-data-application/distribute-credentials-secure/ ("If
you don't specify any permissions, 0644 is used by default");
https://kubernetes.io/docs/concepts/storage/projected-volumes/ (symlinks);
https://docs.python.org/3/library/os.html#os.chmod (Windows: "you can only set the file's
read-only flag").
"""

import os
import stat
import sys

from horkos.secrets.errors import SecretFileRefused
from horkos.secrets.keychain import MAX_BYTES
from horkos.secrets.value import SecretValue


def read_file(path: str) -> SecretValue:
    """The secret in the file at `path`, checked as the module docstring says."""
    try:
        # Checked before opening, so a FIFO is refused rather than waited on, and again on the
        # file opened. Both follow symlinks: the target is what's checked.
        _check_file(path, os.stat(path))
        with open(path, "rb") as file:
            _check_file(path, os.fstat(file.fileno()))
            data = file.read(MAX_BYTES + 3)
    except OSError as error:
        raise SecretFileRefused(
            f"Can't read the secret file {path}: {error.strerror or error}.",
            ["check the path in the _FILE variable, and that you can read the file."],
        ) from None
    return SecretValue(_file_text(path, data))


def _check_file(path: str, info: os.stat_result) -> None:
    if not stat.S_ISREG(info.st_mode):
        raise SecretFileRefused(f"The secret file {path} isn't a regular file.",
                                ["point the _FILE variable at the file itself."])  # fmt: skip
    if sys.platform != "win32" and info.st_mode & 0o077:
        raise SecretFileRefused(
            f"The secret file {path} can be read or written by others: its mode is "
            f"{stat.S_IMODE(info.st_mode):04o}.",
            [
                f"run chmod 600 {path}, so only its owner can read it.",
                "in a container, mount it 0400: mode: 0400 in Compose's long syntax or "
                "Docker's --secret, defaultMode: 0400 in Kubernetes.",
            ],
        )


def _file_text(path: str, data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    stripped = text.removesuffix("\n").removesuffix("\r") if text and text.endswith("\n") else text
    if len(data) > MAX_BYTES + 2 or not stripped:
        what = "is empty" if stripped == "" else "isn't UTF-8 text"
        raise SecretFileRefused(
            f"The secret file {path} {'is over 8 KiB' if len(data) > MAX_BYTES + 2 else what}.",
            ["write only the secret in it, as UTF-8 text."],
        )
    return stripped
