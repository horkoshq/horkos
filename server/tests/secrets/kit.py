"""What the secrets tests share: an in-memory keychain backend, token-shaped values built at run
time, and the check that no output holds any part of a value.

The fake backend lives here, in the tests only. horkos.secrets.backends admits it through
ADMITTED_FOR_TESTS, a dict set from Python, never from the environment. Token-shaped values are
built from pieces when a test runs, so no file in the repository holds one for gitleaks to find.
"""

import secrets
import string
from collections.abc import Iterable

from horkos.secrets import backends

ORIGINAL_KEYRING_CONFIG = backends._keyring_config  # pyright: ignore[reportPrivateUsage]
"""keyring's own config path, before the tests point it elsewhere."""

FAKE = "tests.secrets.kit.FakeBackend"
"""The name the fake backend is admitted under."""

PREFIXES = {
    "anthropic": ("sk-", "ant-", "api03-"),
    "anthropic-admin": ("sk-", "ant-", "admin01-"),
    "github-classic": ("gh", "p_"),
    "github-oauth": ("gh", "o_"),
    "github-user": ("gh", "u_"),
    "github-app": ("gh", "s_"),
    "github-refresh": ("gh", "r_"),
    "github-fine-grained": ("github", "_pat_"),
    "slack-bot": ("xox", "b-"),
    "slack-user": ("xox", "p-"),
    "slack-app": ("xa", "pp-"),
    "slack-rotating": ("xoxe.", "xox", "b-"),
    "slack-rotating-app": ("xoxe.", "xa", "pp-"),
    "slack-refresh": ("xox", "e-"),
    "slack-workflow": ("xw", "fp-"),
    "slack-legacy": ("xox", "s-"),
    "slack-workspace": ("xox", "a-"),
}
"""Each documented format's prefix, in pieces. See horkos.secrets.config_guard for sources."""


def token(kind: str, length: int = 40) -> str:
    """A made-up token in the format `kind`, random each run."""
    alphabet = string.ascii_letters + string.digits
    tail = "".join(secrets.choice(alphabet) for _ in range(length))
    return "".join(PREFIXES[kind]) + tail


def plain_secret() -> str:
    """A made-up secret with no vendor shape: 53 random characters, an odd length to look for,
    and no word that output could hold by chance."""
    return secrets.token_hex(26) + "z"


def assert_hidden(value: str, *outputs: str) -> None:
    """No output holds `value`, nor its first or last 6 characters, nor its length."""
    for text in outputs:
        assert value not in text
        assert value[:6] not in text, "a prefix of the value was shown"
        assert value[-6:] not in text, "a suffix of the value was shown"
        assert f" {len(value)} " not in f" {text} ", "the value's length was shown"


class FakeBackend:
    """An in-memory keychain with the methods Horkos calls, and switches to make it fail."""

    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], str] = {}
        self.failing: set[str] = set()
        self.mangle = False

    def get_password(self, service: str, username: str) -> str | None:
        self._maybe_fail("get")
        return self.entries.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._maybe_fail("set")
        self.entries[service, username] = password + ("!" if self.mangle else "")

    def delete_password(self, service: str, username: str) -> None:
        self._maybe_fail("delete")
        del self.entries[service, username]

    def accounts(self) -> list[str]:
        return sorted(account for _, account in self.entries)

    def _maybe_fail(self, action: str) -> None:
        if action in self.failing:
            raise RuntimeError("the fake keychain is locked")


def every_line(outputs: Iterable[str]) -> str:
    return "\n".join(outputs)


class _Unavailable(type):
    @property
    def priority(cls) -> float:
        raise RuntimeError("The Secret Service daemon is neither running nor activatable")


class Unavailable(metaclass=_Unavailable):
    """A backend class that says it can't work here, as keyring's do on a headless server."""
