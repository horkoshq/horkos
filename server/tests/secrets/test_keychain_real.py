"""The real keychain on this system: set, read, list and unset an entry, then clean up.

These use the allowed backend for this system, never the fake: the macOS login Keychain, Windows
Credential Manager, or the Secret Service on Linux, which CI runs with gnome-keyring inside
`dbus-run-session`, unlocked with a throwaway password (.github/workflows/ci.yml). Everything is
under a project id made for the test, `horkos-test-<hex>`, so no real entry is touched, and it's
removed even when a step fails.

Where no allowed keychain works, as on a headless machine with no Secret Service, the tests skip
with the reason pick() gives. CI sets HORKOS_KEYCHAIN_TESTS=require, so there a missing keychain
fails instead of skipping.
"""

import contextlib
import os
import secrets
from collections.abc import Iterator

import pytest

from horkos.secrets import (
    NoSecureKeychain,
    SecretValue,
    get_secret,
    set_secret,
    unset_secret,
    where_is,
)
from horkos.secrets.keychain import SERVICE, Keychain, pick
from horkos.secrets.store import INDEX, check, custom_names
from tests.secrets.kit import plain_secret

NAME = "horkos-real-test"


@pytest.fixture
def real() -> Keychain:
    try:
        return pick()
    except NoSecureKeychain as error:
        reason = f"{error.what} {' '.join(error.reasons)}"
        if os.environ.get("HORKOS_KEYCHAIN_TESTS") == "require":
            pytest.fail(f"HORKOS_KEYCHAIN_TESTS=require, but: {reason}")
        pytest.skip(reason)


@pytest.fixture
def project(real: Keychain) -> Iterator[str]:
    project = f"horkos-test-{secrets.token_hex(4)}"
    yield project
    for account in (f"{project}/{NAME}", f"{project}/{INDEX}"):
        with contextlib.suppress(Exception):
            real.backend.delete_password(SERVICE, account)


def test_the_backend_is_this_systems_own(real: Keychain) -> None:
    assert real.name.startswith("keyring.backends.")
    assert real.refused == ()


def test_set_read_list_and_unset(real: Keychain, project: str) -> None:
    value = plain_secret()
    saved = set_secret(NAME, SecretValue(value), "project", project, keychain=lambda: real)
    assert saved.keychain == real.described
    assert get_secret(NAME, project) == SecretValue(value)
    found = where_is(NAME, project)
    assert found is not None
    assert found.kind == "keychain-project"
    assert custom_names(real, "project", project) == [NAME]
    assert unset_secret(NAME, "project", project, keychain=lambda: real) is True
    assert get_secret(NAME, project) is None
    assert custom_names(real, "project", project) == []


def test_the_check_leaves_nothing(real: Keychain) -> None:
    check(real)
