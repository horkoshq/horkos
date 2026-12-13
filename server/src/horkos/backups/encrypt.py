"""age encryption: a backup any copy of the standard `age` tool can decrypt, even without Horkos.

**Why the age CLI, not pyrage.** The unit's check for pyrage failed. Its 1.4.0 wheels (abi3, MIT
per its LICENSE file) cover Linux x64 and arm64, macOS and Windows x64, but not Windows arm64, so
Horkos would fail to install there. Its metadata states no licence. Its passphrase API takes the
whole file in memory. It can't read the post-quantum keys age-keygen makes by default since age
1.4. So Horkos runs the `age` CLI, 1.3 or later, from PATH, and says how to install it when it's
missing.

- Passphrase: age's scrypt mode. The age CLI reads a passphrase only from a terminal, so Horkos
  asks for it itself, hidden and twice (or reads it from --passphrase-stdin or the secrets store as
  backup-passphrase), and hands it to age's own batchpass plugin through AGE_PASSPHRASE. That
  variable is set in the age process's environment alone, never in Horkos's, an argument, a log or
  a file. A file made this way decrypts with plain `age -d`, which asks for the passphrase.
- Recipients: X25519 or post-quantum public keys. Nothing secret is needed to make a backup, so
  it suits unattended ones, and the private key stays offline. So that Horkos can still decrypt
  and verify the file it made, it adds one throwaway key of the same kind, made by age-keygen in
  memory and passed back to age on stdin: it never touches the disk and is forgotten once the
  check is done. age refuses to mix post-quantum and classic keys, so the kinds must match.

Output is never armored. age is given the input path and writes to a file Horkos made owner-only,
through its stdout. Sources, checked 13 Dec 2026: the age spec, https://age-encryption.org/v1 (an
scrypt stanza "MUST be the only stanza"; 64 KiB ChaCha20-Poly1305 chunks); age(1) and
age-plugin-batchpass(1), https://github.com/FiloSottile/age; pyrage on https://pypi.org/project/pyrage/.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from horkos.backups.age import INSTALL, age_tool, batchpass, failure, run
from horkos.backups.disk import new_private, remove, sync_file
from horkos.backups.errors import BackupError
from horkos.secrets import SecretValue


@dataclass(frozen=True, slots=True)
class Keys:
    """What encrypts or decrypts: a passphrase, public keys, or identity files and texts."""

    passphrase: SecretValue | None = None
    recipients: tuple[str, ...] = ()
    identities: tuple[Path, ...] = ()
    throwaway: SecretValue | None = None
    """The in-memory key create adds, to verify a file encrypted to keys it can't read."""


def encrypt(plain: Path, out: Path, keys: Keys) -> Keys:
    """Encrypt `plain` into `out`, a new owner-only file. Returns the keys that decrypt it here."""
    age = age_tool()
    if keys.passphrase is not None:
        _to_file([age, "-e", "-j", batchpass(), str(plain)], out, keys.passphrase)
        return keys
    secret, public = _throwaway(keys.recipients)
    pairs = [part for key in (*keys.recipients, public) for part in ("-r", key)]
    _to_file([age, "-e", *pairs, str(plain)], out, None)
    return Keys(throwaway=secret)


def decrypt(cipher: Path, out: Path, keys: Keys) -> None:
    """Decrypt `cipher` into `out`, a new owner-only file. Raises BackupError with the reason."""
    age = age_tool()
    if keys.passphrase is not None:
        _to_file([age, "-d", "-j", batchpass(), str(cipher)], out, keys.passphrase)
        return
    files = [part for each in keys.identities for part in ("-i", str(each))]
    stdin = keys.throwaway.reveal().encode() if keys.throwaway is not None else None
    _to_file([age, "-d", *files, *(["-i", "-"] if stdin else []), str(cipher)], out, None, stdin)


def _throwaway(recipients: tuple[str, ...]) -> tuple[SecretValue, str]:
    quantum = "true" if any(key.startswith("age1pq1") for key in recipients) else "false"
    text = run([age_tool("age-keygen"), f"-pq={quantum}"], None).stdout.decode()
    public = re.search(r"public key: (age1\S+)", text)
    secret = next((line for line in text.splitlines() if line.startswith("AGE-SECRET-KEY-")), "")
    if public is None or not secret:
        raise BackupError(
            "age-keygen didn't print a key.",
            f"check age's install: {INSTALL}.",
            code="backup.age-missing",
        )
    return SecretValue(secret), public.group(1)


def _to_file(
    command: list[str], out: Path, passphrase: SecretValue | None, stdin: bytes | None = None
) -> None:
    extra = {"AGE_PASSPHRASE": passphrase.reveal()} if passphrase is not None else None
    with new_private(out) as file:
        done = run(command, file, extra, stdin)
        sync_file(file)
    if done.returncode != 0:
        remove(out)
        action = "encrypt" if "-e" in command else "decrypt"
        raise failure(done.stderr.decode(errors="replace"), action)
