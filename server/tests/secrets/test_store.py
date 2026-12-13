"""store.py: set and unset write only the keychain, check values first, read back, keep the index
of custom names, and say nothing about a value."""

import re

import pytest

from horkos.secrets import (
    KNOWN_SECRETS,
    BadSecretValue,
    KeychainFailed,
    KnownSecret,
    SecretName,
    SecretValue,
    set_secret,
    unset_secret,
)
from horkos.secrets.keychain import MAX_BYTES, pick
from horkos.secrets.names import FormatHint
from horkos.secrets.store import CHECK_ACCOUNT, check, custom_names
from tests.secrets.kit import FakeBackend, assert_hidden, plain_secret, token

PROJECT = "acme-a1b2c3"


@pytest.fixture
def acme_key(monkeypatch: pytest.MonkeyPatch) -> KnownSecret:
    """A registry entry, as a feature would add one."""
    hint = FormatHint(re.compile(r"ghp_[A-Za-z0-9]{36,}"), "a GitHub token", "GitHub docs")
    entry = KnownSecret(SecretName("acme-key"), "Calls Acme.", "the Acme tracker", "project", hint)
    monkeypatch.setitem(KNOWN_SECRETS, entry.name, entry)
    return entry


def test_set_writes_the_keychain_at_its_scope(fake: FakeBackend) -> None:
    value = plain_secret()
    saved = set_secret("acme-key", SecretValue(value), "project", PROJECT)
    assert fake.entries[("horkos", f"{PROJECT}/acme-key")] == value
    assert (saved.name, saved.scope, saved.keychain, saved.warnings) == (
        "acme-key", "project", "a test", ())  # fmt: skip
    set_secret("acme-key", SecretValue(value), "user")
    assert ("horkos", "user/acme-key") in fake.entries
    assert_hidden(value, repr(saved))


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("", "The value is empty."),
        (" padded", "The value starts or ends with whitespace."),
        ("padded\t", "The value starts or ends with whitespace."),
        ("two\nlines", "The value has a line break or a NUL in it."),
        ("carriage\rreturn", "The value has a line break or a NUL in it."),
        ("nul\x00byte", "The value has a line break or a NUL in it."),
        ("line\u2028separator", "The value has a line break or a NUL in it."),
        ("x" * (MAX_BYTES + 1), "The value is too large for a test."),
    ],
)
def test_bad_values_are_refused_unsaid(fake: FakeBackend, text: str, said: str) -> None:
    with pytest.raises(BadSecretValue) as caught:
        set_secret("acme-key", SecretValue(text), "user")
    assert caught.value.what == said
    assert fake.entries == {}


def test_a_value_that_doesnt_read_back_is_an_error(fake: FakeBackend) -> None:
    fake.mangle = True
    value = plain_secret()
    with pytest.raises(KeychainFailed) as caught:
        set_secret("acme-key", SecretValue(value), "user")
    assert caught.value.what == "a test didn't give back what was saved as acme-key."
    assert_hidden(value, caught.value.what)


def test_a_format_hint_only_warns(acme_key: KnownSecret, fake: FakeBackend) -> None:
    value = plain_secret()
    saved = set_secret("acme-key", SecretValue(value), "user")
    assert saved.warnings == ("This doesn't look like a GitHub token. Saved anyway.",)
    assert_hidden(value, *saved.warnings)
    assert set_secret("acme-key", SecretValue(token("github-classic")), "user").warnings == ()


def test_custom_names_are_indexed_and_known_ones_arent(acme_key: KnownSecret) -> None:
    chosen = pick({})
    set_secret("acme-key", SecretValue("a"), "project", PROJECT)
    set_secret("plugin-token", SecretValue("b"), "project", PROJECT)
    set_secret("other-token", SecretValue("c"), "user")
    assert custom_names(chosen, "project", PROJECT) == ["plugin-token"]
    assert custom_names(chosen, "user", None) == ["other-token"]
    assert custom_names(chosen, "project", None) == []
    assert unset_secret("plugin-token", "project", PROJECT) is True
    assert custom_names(chosen, "project", PROJECT) == []
    assert unset_secret("plugin-token", "project", PROJECT) is False


def test_the_index_skips_names_it_cant_read(fake: FakeBackend) -> None:
    fake.entries["horkos", "user/.names"] = "good-name\nBad Name\n"
    assert custom_names(pick({}), "user", None) == ["good-name"]


def test_the_index_isnt_a_revealed_value(fake: FakeBackend) -> None:
    from horkos.secrets import revealed_values

    set_secret("plugin-token", SecretValue(plain_secret()), "user")
    custom_names(pick({}), "user", None)
    assert all(each != SecretValue("plugin-token") for each in revealed_values())


def test_check_leaves_nothing_behind(fake: FakeBackend) -> None:
    check(pick({}))
    assert fake.entries == {}


def test_check_fails_when_the_keychain_mangles(fake: FakeBackend) -> None:
    fake.mangle = True
    with pytest.raises(KeychainFailed, match="didn't give back a test entry"):
        check(pick({}))
    assert not [each for each in fake.accounts() if each.startswith(CHECK_ACCOUNT)]


def test_unset_of_a_known_name_leaves_the_index(acme_key: KnownSecret, fake: FakeBackend) -> None:
    set_secret("acme-key", SecretValue("a"), "user")
    assert unset_secret("acme-key", "user") is True
    assert fake.entries == {}
