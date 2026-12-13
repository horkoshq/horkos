"""sources.py: the lookup order, project over user, and the read API's errors."""

import os
from pathlib import Path

import pytest

from horkos.secrets import (
    MissingSecret,
    NoSecureKeychain,
    SecretName,
    SecretValue,
    get_secret,
    require_secret,
    where_is,
)
from horkos.secrets import keychain as keychain_module
from horkos.secrets.sources import account, find
from tests.secrets.kit import FakeBackend, assert_hidden, plain_secret

NAME = SecretName("acme-key")
PROJECT = "acme-a1b2c3"


def store(fake: FakeBackend, where: str, value: str) -> None:
    fake.entries["horkos", where] = value


def owner_only_file(folder: Path, value: str) -> Path:
    path = folder / "acme-key"
    path.write_text(value + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


def test_accounts() -> None:
    assert account(NAME, "user", None) == "user/acme-key"
    assert account(NAME, "project", PROJECT) == f"{PROJECT}/acme-key"
    with pytest.raises(ValueError, match="project's id"):
        account(NAME, "project", None)


def test_the_first_source_wins_in_order(
    fake: FakeBackend, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    values = {kind: plain_secret() for kind in ("env", "file", "project", "user")}
    store(fake, f"user/{NAME}", values["user"])
    assert where_is(NAME, PROJECT).kind == "keychain-user"  # type: ignore[union-attr]
    store(fake, f"{PROJECT}/{NAME}", values["project"])
    assert where_is(NAME, PROJECT).kind == "keychain-project"  # type: ignore[union-attr]
    assert get_secret(NAME, PROJECT) == SecretValue(values["project"])
    assert get_secret(NAME) == SecretValue(values["user"])  # No project: the user's entry.
    path = owner_only_file(tmp_path, values["file"])
    monkeypatch.setenv(NAME.file_variable, str(path))
    assert where_is(NAME, PROJECT).kind == "file"  # type: ignore[union-attr]
    assert get_secret(NAME, PROJECT) == SecretValue(values["file"])
    monkeypatch.setenv(NAME.variable, values["env"])
    found = where_is(NAME, PROJECT)
    assert found is not None
    assert (found.kind, found.detail, found.label) == (
        "environment",
        "HORKOS_SECRET_ACME_KEY",
        "environment",
    )
    assert require_secret(NAME, PROJECT) == SecretValue(values["env"])


def test_an_empty_variable_counts_as_unset(
    fake: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(NAME.variable, "")
    store(fake, f"user/{NAME}", plain_secret())
    assert where_is(NAME).kind == "keychain-user"  # type: ignore[union-attr]


def test_the_environment_needs_no_keychain(monkeypatch: pytest.MonkeyPatch) -> None:
    value = plain_secret()
    monkeypatch.setenv(NAME.variable, value)

    def no_keychain() -> keychain_module.Keychain:
        raise AssertionError("the keychain was opened")

    found = find(NAME, PROJECT, environ=os.environ, keychain=no_keychain)
    assert found is not None
    assert found[1] == SecretValue(value)


def test_missing_says_how_to_set_it_and_nothing_else() -> None:
    assert get_secret(NAME) is None
    assert where_is(NAME) is None
    with pytest.raises(MissingSecret) as caught:
        require_secret(NAME)
    assert caught.value.what == "The secret acme-key isn't set."
    assert caught.value.fixes == (
        "run horkos secret set acme-key, or set HORKOS_SECRET_ACME_KEY on a server.",
    )


def test_no_keychain_is_an_error_not_a_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(keychain_module, "ADMITTED_FOR_TESTS", {})
    with pytest.raises(NoSecureKeychain):
        get_secret(NAME)


def test_a_value_from_any_source_never_prints(
    fake: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = plain_secret()
    store(fake, f"user/{NAME}", value)
    found = get_secret(NAME)
    assert found is not None
    assert_hidden(value, str(found), repr(found), f"{found}", str(where_is(NAME)))
