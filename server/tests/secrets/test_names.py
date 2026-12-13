"""names.py: secret names, their variables, the registry and format hints."""

import re

import pytest

from horkos.secrets import KNOWN_SECRETS, SecretName
from horkos.secrets.names import (
    BadSecretName,
    FormatHint,
    KnownSecret,
    known,
    name_from_variable,
)
from tests.secrets.kit import token


@pytest.mark.parametrize("text", ["github-token", "a", "anthropic-api-key", "key2", "a-1-b"])
def test_good_names(text: str) -> None:
    assert SecretName(text) == text


@pytest.mark.parametrize(
    "text", ["", "Github", "a_b", "a--b", "-a", "a-", "1a", "a b", "a.b", "x" * 65, "acme-file"]
)
def test_bad_names_are_refused(text: str) -> None:
    with pytest.raises(BadSecretName):
        SecretName(text)


def test_a_bad_name_is_never_repeated_in_the_error() -> None:
    # Someone pastes the token where the name goes: the error must not print it back.
    pasted = token("github-classic")
    with pytest.raises(BadSecretName) as caught:
        SecretName(pasted)
    assert pasted not in str(caught.value)
    assert pasted[:8] not in str(caught.value)


def test_each_name_has_one_variable_and_one_file_variable() -> None:
    name = SecretName("github-token")
    assert name.variable == "HORKOS_SECRET_GITHUB_TOKEN"
    assert name.file_variable == "HORKOS_SECRET_GITHUB_TOKEN_FILE"
    # One underscore after HORKOS: never a HORKOS_<SECTION>__<KEY> config override.
    assert "__" not in name.variable


@pytest.mark.parametrize(
    ("variable", "name"),
    [
        ("HORKOS_SECRET_GITHUB_TOKEN", "github-token"),
        ("HORKOS_SECRET_GITHUB_TOKEN_FILE", "github-token"),
        ("horkos_secret_acme_key", "acme-key"),
        ("HORKOS_SECRET_", None),
        ("HORKOS_SECRET_BAD__NAME", None),
        ("HORKOS_CONFIG", None),
        ("PATH", None),
    ],
)
def test_name_from_variable(variable: str, name: str | None) -> None:
    assert name_from_variable(variable) == name


def test_the_registry_holds_each_features_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    # Each feature's unit adds its own entry: backups, the first.
    assert list(KNOWN_SECRETS) == ["backup-passphrase"]
    assert KNOWN_SECRETS[SecretName("backup-passphrase")].scope == "project"
    hint = FormatHint(re.compile(r"acme_[a-z0-9]{8,}"), "an Acme key, acme_...", "acme docs")
    entry = KnownSecret(SecretName("acme-key"), "Calls Acme.", "the Acme engine", "user", hint)
    monkeypatch.setitem(KNOWN_SECRETS, entry.name, entry)
    assert known(SecretName("acme-key")) is entry
    assert known(SecretName("other")) is None
    assert hint.matches("acme_12345678")
    assert not hint.matches("nope")
