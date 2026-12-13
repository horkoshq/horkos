"""horkos.secrets: the one way Horkos stores and reads API keys and tokens.

    get_secret("github-token", project=...)
        │
        ├─ 1. HORKOS_SECRET_GITHUB_TOKEN            environment: CI, containers, servers
        ├─ 2. HORKOS_SECRET_GITHUB_TOKEN_FILE       an owner-only file: Docker, Kubernetes
        ├─ 3. keychain  horkos / <project id>/github-token    this project
        └─ 4. keychain  horkos / user/github-token            every project of this user
              │
              └─ an allowed OS keychain only: macOS Keychain, Windows Credential Manager,
                 the Secret Service or KWallet. Never a file, never horkos.yaml.

    SecretValue ── prints as SecretValue(****); .reveal() is the only way to the text
    child_environment() ── every process Horkos starts: no HORKOS_SECRET_* in it

The guarantees, each kept by one module:

- No plaintext store, ever: only allowlisted backends (keychain.py).
- A value never prints: not in a log, an error, a traceback, --json or a pickle (value.py,
  errors.py), and no command shows one (commands.py has no get or show).
- A value is never a command-line argument, where shell history and the process list keep it.
- No child process sees the operator's keys unless given one on purpose (environment.py).
- No secret sits in horkos.yaml, or comes in through a config override (config_guard.py).
- A secret file others can read is refused (sources.py).

What it can't do: protect a secret from malware or anyone running as the same user, from
administrators, or from a memory dump; Python can't wipe a string. See docs/adr/0008-secrets.md
and docs/reference/secrets.md. Import from this package; `horkos secret` lives in
horkos.secrets.commands, imported by the CLI only, as it reads the config.
"""

from horkos.secrets.environment import child_environment
from horkos.secrets.errors import (
    BadSecretValue,
    KeychainFailed,
    MissingSecret,
    NoSecureKeychain,
    SecretFileRefused,
    SecretsError,
)
from horkos.secrets.names import KNOWN_SECRETS, KnownSecret, Scope, SecretName
from horkos.secrets.sources import Where, get_secret, require_secret, where_is
from horkos.secrets.store import set_secret, unset_secret
from horkos.secrets.value import SecretValue, revealed_values

__all__ = [
    "KNOWN_SECRETS",
    "BadSecretValue",
    "KeychainFailed",
    "KnownSecret",
    "MissingSecret",
    "NoSecureKeychain",
    "Scope",
    "SecretFileRefused",
    "SecretName",
    "SecretValue",
    "SecretsError",
    "Where",
    "child_environment",
    "get_secret",
    "require_secret",
    "revealed_values",
    "set_secret",
    "unset_secret",
    "where_is",
]
