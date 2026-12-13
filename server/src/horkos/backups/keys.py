"""How a command gets the keys for a backup: never from an argument, a log or a file Horkos writes.

To encrypt: --to RECIPIENT, public keys, given as arguments since nothing in them is secret; or
--encrypt, a passphrase, from --passphrase-stdin (one line from a pipe), the secrets store as
backup-passphrase (for scripts: HORKOS_SECRET_BACKUP_PASSPHRASE or the keychain), or else the
hidden prompt, asked twice; or else backups.encrypt_to from horkos.yaml. To decrypt: the backup's
age header says which it needs. A passphrase comes the same ways, asked once; private keys come
from --identity FILE, age identity files that stay where they are. The hidden prompt is getpass:
when it can't turn echo off, Horkos refuses rather than show what's typed (horkos.secrets.prompt).
"""

import getpass
import sys
import warnings
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from horkos.backups.age import kind
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError
from horkos.output.terminal import is_tty
from horkos.secrets import KNOWN_SECRETS, SecretsError, SecretValue, get_secret

NAME = next(name for name in KNOWN_SECRETS if name == "backup-passphrase")
type Ask = Callable[[str], str]


def refused(what: str) -> BackupError:
    return BackupError(
        f"{what} Nothing was changed.",
        "type it at the hidden prompt, pipe it in with --passphrase-stdin, or set "
        f"it with horkos secret set {NAME}.",
        code="backup.passphrase-refused",
    )


def passphrase(
    project: str | None,
    use_stdin: bool,
    *,
    twice: bool,
    stdin: TextIO | None = None,
    ask: Ask | None = None,
) -> SecretValue:
    """The passphrase: from stdin with `use_stdin`, else the secrets store, else the prompt."""
    source = stdin or sys.stdin
    if use_stdin:
        if is_tty(source):
            raise refused("--passphrase-stdin reads from a pipe, and here it's a terminal.")
        found = SecretValue(source.readline().removesuffix("\n").removesuffix("\r"))
    else:
        try:
            stored = get_secret(NAME, project)
        except SecretsError:
            stored = None  # No keychain here: the prompt or stdin is the way.
        if stored is not None:
            return stored
        if not is_tty(source):
            raise refused("The backup's passphrase is needed, and there's no terminal to ask on.")
        found = _hidden(ask or getpass.getpass, "Passphrase for the backup (hidden): ")
        if twice and _hidden(ask or getpass.getpass, "Again, to confirm (hidden): ") != found:
            raise refused("The two passphrases differ.")
    if not found.reveal():
        raise refused("The passphrase is empty.")
    return found


def _hidden(ask: Ask, prompt: str) -> SecretValue:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return SecretValue(ask(prompt))
        except getpass.GetPassWarning:
            raise refused("This terminal can't hide what you type.") from None
        except EOFError:
            raise refused("The input closed before a passphrase was typed.") from None


def for_encrypting(
    project: str | None,
    encrypt: bool,
    to: tuple[str, ...],
    use_stdin: bool,
    configured: tuple[str, ...],
) -> Keys | None:
    """The keys a new backup is encrypted with, or None to leave it plain."""
    if encrypt and to:
        raise BackupError(
            "--encrypt and --to can't be used together.",
            "pick one: a passphrase, or public keys.",
            code="backup.failed",
        )
    if encrypt or (use_stdin and not to):
        return Keys(passphrase=passphrase(project, use_stdin, twice=True))
    return Keys(recipients=to or configured) if to or configured else None


def for_decrypting(
    path: Path, project: str | None, identities: tuple[Path, ...], use_stdin: bool
) -> Keys | None:
    """The keys to read the backup at `path`, by its age header, or None when it's plain."""
    found = kind(path) if path.is_file() else None
    if found == "passphrase":
        return Keys(passphrase=passphrase(project, use_stdin, twice=False))
    if found == "keys":
        return Keys(identities=identities) if identities else None
    return None
