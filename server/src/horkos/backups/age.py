"""Running the age CLI: finding it, running it with a scrubbed environment, reading its errors.

Horkos needs age 1.3 or later, for its batchpass plugin (age-plugin-batchpass, shipped with it)
and age-keygen -pq. Each run gets child_environment: no HORKOS_SECRET_ variable ever reaches it,
and a passphrase only as AGE_PASSPHRASE, in that one process's environment. age's own error words
are kept in Horkos's messages: they never hold a key or a passphrase.
"""

import re
import shutil
import subprocess
from pathlib import Path
from typing import BinaryIO, Literal

from horkos.backups.errors import BackupError
from horkos.secrets import child_environment

INSTALL = "https://github.com/FiloSottile/age#installation"
MIN_AGE = (1, 3, 0)
"""batchpass and age-keygen -pq came with age 1.3.0."""
HEADER = b"age-encryption.org/v1\n"
TIMEOUT = 24 * 3600
"""age streams at disk speed; this only stops a process that hangs."""
PLUGIN = "age-plugin-batchpass"


def missing(what: str) -> BackupError:
    return BackupError(
        f"Encrypted backups need age 1.3 or later, and {what}.",
        f"install age from {INSTALL}, then try again. Nothing was changed.",
        code="backup.age-missing",
    )


def age_tool(name: str = "age") -> str:
    """The path of `name`, age 1.3 or later. Raises BackupError with how to install it."""
    found = shutil.which(name)
    version = run([found, "--version"], None).stdout.decode() if found else ""
    numbers = tuple(int(n) for n in re.findall(r"\d+", version)[:3])
    if found is None or numbers < MIN_AGE:
        raise missing(
            f"{name} {version.strip()} is too old" if found else f"{name} isn't installed"
        )
    return found


def batchpass() -> str:
    """The plugin name for age -j, once its program is on PATH: age runs it by that name."""
    if shutil.which(PLUGIN) is None:
        raise missing(f"{PLUGIN}, which comes with it, isn't on the PATH")
    return "batchpass"


def kind(path: Path) -> Literal["passphrase", "keys"] | None:
    """How the file at `path` is encrypted, from its age header, or None when it isn't."""
    with path.open("rb") as file:
        if file.read(len(HEADER)) != HEADER:
            return None
        stanza = file.readline(256)
    return "passphrase" if stanza.startswith(b"-> scrypt ") else "keys"


def run(
    command: list[str],
    stdout: BinaryIO | None,
    extra: dict[str, str] | None = None,
    stdin: bytes | None = None,
) -> "subprocess.CompletedProcess[bytes]":
    """Run age: never with a HORKOS_SECRET_ variable, and the passphrase in its environment only."""
    return subprocess.run(  # noqa: S603 - age, found on PATH, with arguments Horkos made
        command,
        input=stdin if stdin is not None else b"",
        stdout=stdout if stdout is not None else subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=child_environment(extra),
        timeout=TIMEOUT,
        check=False,
    )


def failure(stderr: str, action: str) -> BackupError:
    """What age's error means, in Horkos's words. Its own message is kept: it never holds a key."""
    said = next(
        (
            line.removeprefix("age: error: ")
            for line in stderr.splitlines()
            if line.startswith("age: error:")
        ),
        stderr.strip() or "no reason given",
    )
    if "incorrect passphrase" in said:
        return BackupError(
            "The passphrase is wrong: the backup can't be decrypted with it.",
            "type the passphrase it was made with. Nothing was changed.",
            code="backup.wrong-passphrase",
        )
    if "no identity matched" in said:
        return BackupError(
            "None of the keys given can decrypt this backup.",
            "pass the private key it was encrypted to with --identity FILE. Nothing was changed.",
            code="backup.wrong-key",
        )
    return BackupError(
        f"age couldn't {action} the backup: {said}",
        "check the file and the keys, then try again. Nothing was changed.",
        code="backup.age-failed",
    )
