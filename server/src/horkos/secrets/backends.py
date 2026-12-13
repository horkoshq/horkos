"""The keychain backends Horkos allows on each system, and the ones it refuses by name.

The leak it prevents: a secret stored in a plaintext or home-made "encrypted" file, which
anything running as the user, any backup and any sync tool can read. keyring picks a backend
from PYTHON_KEYRING_BACKEND, then its keyringrc.cfg, then every installed backend by priority,
third-party plugins included, down to keyrings.alt's files. Horkos never asks it to pick, never
calls `keyring.get_keyring()`, and never imports a backend it doesn't allow. It builds one of
these itself:

| System  | Allowed backend                                                  |
| ------- | ---------------------------------------------------------------- |
| macOS   | keyring.backends.macOS.Keyring: the login Keychain               |
| Windows | keyring.backends.Windows.WinVaultKeyring: Credential Manager     |
| Linux   | keyring.backends.SecretService.Keyring, then kwallet.DBusKeyring |

A backend named in PYTHON_KEYRING_BACKEND or keyringrc.cfg is used only when it's on this list
for this system, such as KWallet over the Secret Service. Any other is refused by name, with the
reason, and never loaded: keyrings.alt, the null and fail backends, the chainer, a plugin. When
no allowed backend works, there's no fallback: NoSecureKeychain says so, with the safe options.

Sources, checked 13 Dec 2026: keyring 25.7.0's core.py, backend.py and
backends/ (https://github.com/jaraco/keyring); Windows' blob limit, CRED_MAX_CREDENTIAL_BLOB_SIZE
in https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw.
"""

import configparser
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

ENV_BACKEND = "PYTHON_KEYRING_BACKEND"
WINDOWS = "keyring.backends.Windows.WinVaultKeyring"

ALLOWED: Mapping[str, Mapping[str, str]] = {
    "darwin": {"keyring.backends.macOS.Keyring": "the macOS Keychain"},
    "win32": {WINDOWS: "Windows Credential Manager"},
    "linux": {
        "keyring.backends.SecretService.Keyring": "the Secret Service keyring",
        "keyring.backends.kwallet.DBusKeyring": "KWallet",
    },
}
REFUSED: Mapping[str, str] = {
    "keyrings.alt.file.PlaintextKeyring": "it keeps secrets in a plaintext file",
    "keyrings.alt.file.EncryptedKeyring": "it keeps secrets in a file whose password is typed "
    "into each process, so anything running as you can read it",
    "keyring.backends.null.Keyring": "it stores nothing and finds nothing",
    "keyring.backends.fail.Keyring": "it refuses everything",
    "keyring.backends.chainer.ChainerBackend": "it tries every installed backend, plaintext "
    "ones included",
}
OTHER = "it isn't one of the OS keychains Horkos allows, and Horkos can't vouch for it"
ADMITTED_FOR_TESTS: dict[str, Callable[[], Any]] = {}
"""Backends a test admits, by name. Set only from Python, never from the environment."""


@dataclass(frozen=True, slots=True)
class Refusal:
    """A backend someone configured that Horkos won't use: where it was named, and why."""

    backend: str
    where: str
    reason: str


def configured(environ: Mapping[str, str], platform: str = sys.platform) -> list[Refusal]:
    """Each backend named in PYTHON_KEYRING_BACKEND or keyringrc.cfg, with its refusal reason,
    or an empty reason when it's allowed on `platform`. A name is compared, never imported."""
    named: list[tuple[str, str]] = []
    if environ.get(ENV_BACKEND, "").strip():
        named.append((environ[ENV_BACKEND].strip(), ENV_BACKEND))
    path = _keyring_config()
    parser = configparser.RawConfigParser()
    try:
        parser.read(path, encoding="utf-8")
        named.append((parser.get("backend", "default-keyring").strip(), path))
    except (configparser.Error, OSError, UnicodeDecodeError):
        pass
    return [Refusal(name, where, _reason(name, platform)) for name, where in named]


def _keyring_config() -> str:
    from keyring.util import platform_  # Paths only: importing it picks no backend.

    return str(platform_.config_root() / "keyringrc.cfg")


def _reason(name: str, platform: str) -> str:
    if name in ALLOWED.get(platform, {}) or name in ADMITTED_FOR_TESTS:
        return ""
    return REFUSED.get(name, OTHER)
