"""The ways getting or storing a secret can fail, each with what happened and how to fix it.

No error here ever holds a secret's value, or its length, prefix or suffix: only the secret's
name, where Horkos looked, and what to do. An error's text is printed, logged and put in --json,
so the leak each one prevents is the one it would otherwise cause.
"""

from collections.abc import Sequence

UNLOCK_FIX = (
    "install and unlock a Secret Service: GNOME Keyring "
    "(https://wiki.gnome.org/Projects/GnomeKeyring) or KeePassXC "
    "(https://keepassxc.org/docs/KeePassXC_UserGuide#_secret_service_integration)."
)


class SecretsError(Exception):
    """A secret couldn't be read or stored. `what` says why; `fixes` say what to do; `code` is
    its code in horkos.errors: fixed by each subclass, given where the base class is raised."""

    code: str

    def __init__(self, what: str, fixes: Sequence[str] = (), *, code: str | None = None) -> None:
        self.what = what
        self.fixes = tuple(fixes)
        if code is not None:
            self.code = code
        super().__init__(what)


class MissingSecret(SecretsError):  # noqa: N818 (named for what happened)
    """No source has the secret. The fix says how to set it."""

    code = "secrets.missing"


class NoSecureKeychain(SecretsError):  # noqa: N818 (named for what happened)
    """No allowed keychain works here: none installed, none running, or locked.

    Horkos never falls back to a file. `reasons` says why each allowed backend was passed over.
    """

    code = "secrets.no-secure-keychain"

    def __init__(self, what: str, reasons: Sequence[str] = (), fixes: Sequence[str] = ()) -> None:
        self.reasons = tuple(reasons)
        super().__init__(what, fixes)


class KeychainFailed(SecretsError):  # noqa: N818 (named for what happened)
    """The keychain was there, but refused or failed a read, write or delete."""

    code = "secrets.keychain-failed"


class SecretFileRefused(SecretsError):  # noqa: N818 (named for what happened)
    """A HORKOS_SECRET_<NAME>_FILE that others could read, or that isn't a small regular file of
    text. Refused rather than skipped, so a wrong file is fixed, not silently ignored."""

    code = "secrets.file-refused"


class BadSecretValue(SecretsError):  # noqa: N818 (named for what happened)
    """A value `horkos secret set` won't store: empty, padded, with a line break or a NUL, or
    too large for the keychain. Says which, never what the value is."""

    code = "secrets.bad-value"


def no_keychain_fixes(platform: str) -> list[str]:
    """The two safe ways forward when no secure keychain works. Never a file Horkos writes."""
    unlock = (
        UNLOCK_FIX
        if platform.startswith("linux")
        else "sign in at this computer's desktop, where your login keychain is unlocked, and run "
        "the command there."
    )
    return [
        "set HORKOS_SECRET_<NAME>, or HORKOS_SECRET_<NAME>_FILE naming an owner-only file that "
        "holds it, as docs/reference/secrets.md shows for servers and containers.",
        unlock,
    ]
