"""The OS keychain: reads and writes through the one allowed backend this system has.

horkos.secrets.backends holds the allowlist, and why each other backend is refused; `pick`
builds the first allowed backend that works here, and never asks keyring to choose. When none
works there's no fallback to a file: NoSecureKeychain says so, with the safe options.

Every entry is a generic password under the service `horkos`, account `<scope>/<name>`: `user`
or the project's id. Size limits: Windows' CRED_MAX_CREDENTIAL_BLOB_SIZE is 5*512 bytes, and
keyring writes UTF-16 there, so 1280 UTF-16 units; elsewhere Horkos caps a value at 8 KiB, far
over any API key or token. Source, checked 13 Dec 2026:
https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw
"""

import importlib
import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from horkos.secrets.backends import ADMITTED_FOR_TESTS, ALLOWED, WINDOWS, Refusal, configured
from horkos.secrets.errors import KeychainFailed, NoSecureKeychain, no_keychain_fixes
from horkos.secrets.value import SecretValue

SERVICE = "horkos"
WINDOWS_BLOB_BYTES = 5 * 512  # CRED_MAX_CREDENTIAL_BLOB_SIZE; keyring writes UTF-16.
MAX_BYTES = 8192  # Horkos's own cap everywhere else.


@dataclass(frozen=True)
class Keychain:
    """One allowed backend, and the reads and writes Horkos makes with it."""

    backend: Any
    name: str
    described: str
    refused: tuple[Refusal, ...] = ()

    @property
    def max_bytes(self) -> int:
        return WINDOWS_BLOB_BYTES if self.name == WINDOWS else MAX_BYTES

    def fits(self, text: str) -> bool:
        """Whether `text` is under this backend's size limit, as it encodes it."""
        if self.name == WINDOWS:
            return len(text.encode("utf-16-le")) <= WINDOWS_BLOB_BYTES
        return len(text.encode("utf-8")) <= MAX_BYTES

    def read(self, account: str) -> SecretValue | None:
        text = self.read_plain(account)
        return None if text is None else SecretValue(text)

    def write(self, account: str, value: SecretValue) -> None:
        self.write_plain(account, value.reveal())

    def read_plain(self, account: str) -> str | None:
        """An entry's text as is: only for the index of names (horkos.secrets.store), which
        holds no secret and must not reach the redaction list."""
        return self._call("read", self.backend.get_password, SERVICE, account)

    def write_plain(self, account: str, text: str) -> None:
        self._call("write", self.backend.set_password, SERVICE, account, text)

    def delete(self, account: str) -> bool:
        """Remove the entry. False when there was none."""
        if self.read(account) is None:
            return False
        self._call("delete", self.backend.delete_password, SERVICE, account)
        return True

    def _call(self, action: str, method: Callable[..., Any], *args: str) -> Any:
        try:
            return method(*args)
        except Exception as error:
            # The type and keyring's own text name the cause; neither holds the value. Not
            # chained: a traceback would show the arguments' frames to anyone reading a log.
            what = f"{self.described} refused to {action} an entry: {type(error).__name__}"
            detail = str(error) if type(error).__module__.startswith("keyring") else ""
            raise KeychainFailed(
                f"{what}{': ' + detail if detail else ''}.",
                ["unlock your keychain, then run the command again.", "run horkos secret check."],
            ) from None


def pick(environ: Mapping[str, str] | None = None, platform: str = sys.platform) -> Keychain:
    """The allowed backend that works here, the configured one first when it's allowed.

    Raises NoSecureKeychain, with each backend's reason, when none works."""
    environ = os.environ if environ is None else environ
    refusals = configured(environ, platform)
    candidates = {**ALLOWED.get(platform, {}), **dict.fromkeys(ADMITTED_FOR_TESTS, "a test")}
    wanted = [each.backend for each in refusals if not each.reason]
    order = [*(n for n in wanted if n in candidates), *(n for n in candidates if n not in wanted)]
    refused = tuple(each for each in refusals if each.reason)
    reasons = [f"{each.backend}, named in {each.where}: {each.reason}." for each in refused]
    for name in order:
        try:
            backend = _build(name)
        except Exception as error:  # A backend says it can't work by raising: RuntimeError.
            reasons.append(f"{candidates[name]}: {error or type(error).__name__}.")
            continue
        return Keychain(backend, name, candidates[name], refused)
    what = "No secure keychain is available, and Horkos never falls back to a file."
    raise NoSecureKeychain(what, reasons, no_keychain_fixes(platform))


def _build(name: str) -> Any:
    if name in ADMITTED_FOR_TESTS:
        return ADMITTED_FOR_TESTS[name]()
    module, _, attribute = name.rpartition(".")  # Only ever a name from ALLOWED.
    backend_class = getattr(importlib.import_module(module), attribute)
    backend_class.priority  # noqa: B018 - raises RuntimeError when it can't work here.
    return backend_class()
