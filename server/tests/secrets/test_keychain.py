"""keychain.py and backends.py: only allowlisted backends, refused ones named and never loaded,
no fallback when none works, and failures that say what happened without a value."""

import sys
from pathlib import Path

import keyring.errors
import pytest

from horkos.secrets import KeychainFailed, NoSecureKeychain, SecretValue, backends, keychain
from horkos.secrets.keychain import MAX_BYTES, WINDOWS, Keychain, pick
from tests.secrets.kit import (
    FAKE,
    ORIGINAL_KEYRING_CONFIG,
    FakeBackend,
    assert_hidden,
    plain_secret,
)

ORIGINAL_ALLOWED = {platform: dict(names) for platform, names in backends.ALLOWED.items()}
UNAVAILABLE = "tests.secrets.kit.Unavailable"


def test_the_allowlist_is_each_systems_own_keychain() -> None:
    assert ORIGINAL_ALLOWED == {
        "darwin": {"keyring.backends.macOS.Keyring": "the macOS Keychain"},
        "win32": {"keyring.backends.Windows.WinVaultKeyring": "Windows Credential Manager"},
        "linux": {
            "keyring.backends.SecretService.Keyring": "the Secret Service keyring",
            "keyring.backends.kwallet.DBusKeyring": "KWallet",
        },
    }


def test_the_fake_is_admitted_only_from_python(fake: FakeBackend) -> None:
    chosen = pick({})
    assert chosen.backend is fake
    assert chosen.name == FAKE
    assert not hasattr(backends, "ENV_ADMIT"), "no variable can admit a backend"


@pytest.mark.parametrize(
    ("named", "reason"),
    [
        ("keyrings.alt.file.PlaintextKeyring", "it keeps secrets in a plaintext file"),
        ("keyrings.alt.file.EncryptedKeyring", "it keeps secrets in a file whose password"),
        ("keyring.backends.null.Keyring", "it stores nothing and finds nothing"),
        ("keyring.backends.fail.Keyring", "it refuses everything"),
        ("keyring.backends.chainer.ChainerBackend", "it tries every installed backend"),
        ("acme_plugin.backend.Keyring", "it isn't one of the OS keychains Horkos allows"),
    ],
)
def test_a_backend_named_in_the_environment_is_refused_by_name(named: str, reason: str) -> None:
    chosen = pick({"PYTHON_KEYRING_BACKEND": named})
    [refusal] = chosen.refused
    assert (refusal.backend, refusal.where) == (named, "PYTHON_KEYRING_BACKEND")
    assert refusal.reason.startswith(reason)
    assert chosen.name == FAKE  # Horkos's own pick, not the one named.
    assert "acme_plugin" not in sys.modules
    assert "keyrings" not in sys.modules


def test_a_backend_in_keyrings_config_file_is_refused_too(tmp_path: Path) -> None:
    (tmp_path / "keyringrc.cfg").write_text(
        "[backend]\ndefault-keyring=keyrings.alt.file.PlaintextKeyring\n", encoding="utf-8"
    )
    [refusal] = pick({}).refused
    assert refusal.backend == "keyrings.alt.file.PlaintextKeyring"
    assert refusal.where == str(tmp_path / "keyringrc.cfg")


@pytest.mark.parametrize("text", ["[backend]\n", "not ini", "[other]\nx=1\n"])
def test_a_config_file_without_a_backend_names_none(tmp_path: Path, text: str) -> None:
    (tmp_path / "keyringrc.cfg").write_text(text, encoding="utf-8")
    assert pick({}).refused == ()


def test_an_allowed_backend_named_is_preferred(monkeypatch: pytest.MonkeyPatch) -> None:
    other = FakeBackend()
    monkeypatch.setitem(backends.ADMITTED_FOR_TESTS, "tests.secrets.kit.Other", lambda: other)
    assert pick({}).backend is not other
    chosen = pick({"PYTHON_KEYRING_BACKEND": "tests.secrets.kit.Other"})
    assert chosen.backend is other
    assert chosen.refused == ()


def test_no_working_backend_is_no_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(keychain, "ADMITTED_FOR_TESTS", {})
    monkeypatch.setattr(keychain, "ALLOWED", {"linux": {UNAVAILABLE: "the Secret Service"}})
    monkeypatch.setattr(backends, "ALLOWED", {"linux": {UNAVAILABLE: "the Secret Service"}})
    env = {"PYTHON_KEYRING_BACKEND": "keyrings.alt.file.PlaintextKeyring"}
    with pytest.raises(NoSecureKeychain) as caught:
        pick(env, platform="linux")
    error = caught.value
    assert error.what == "No secure keychain is available, and Horkos never falls back to a file."
    assert error.reasons == (
        "keyrings.alt.file.PlaintextKeyring, named in PYTHON_KEYRING_BACKEND: it keeps secrets "
        "in a plaintext file.",
        "the Secret Service: The Secret Service daemon is neither running nor activatable.",
    )
    assert error.fixes[0].startswith("set HORKOS_SECRET_<NAME>, or HORKOS_SECRET_<NAME>_FILE")
    assert "GNOME Keyring" in error.fixes[1]
    assert "KeePassXC" in error.fixes[1]


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_the_desktop_fix_off_linux(monkeypatch: pytest.MonkeyPatch, platform: str) -> None:
    monkeypatch.setattr(keychain, "ADMITTED_FOR_TESTS", {})
    with pytest.raises(NoSecureKeychain) as caught:
        pick({}, platform=platform)
    assert caught.value.fixes[1].startswith("sign in at this computer's desktop")


def test_a_failing_backend_says_what_failed_without_the_value(fake: FakeBackend) -> None:
    chosen = pick({})
    value = plain_secret()
    fake.failing = {"set"}
    with pytest.raises(KeychainFailed) as caught:
        chosen.write("user/acme-key", SecretValue(value))
    assert caught.value.what == "a test refused to write an entry: RuntimeError."
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__
    assert_hidden(value, caught.value.what, *caught.value.fixes)


def test_keyrings_own_message_is_kept(monkeypatch: pytest.MonkeyPatch, fake: FakeBackend) -> None:
    def locked(service: str, username: str) -> str | None:
        raise keyring.errors.KeyringLocked("Failed to unlock the collection!")

    monkeypatch.setattr(fake, "get_password", locked)
    with pytest.raises(KeychainFailed, match="KeyringLocked: Failed to unlock the collection!"):
        pick({}).read("user/acme-key")


def test_delete_says_whether_there_was_an_entry(fake: FakeBackend) -> None:
    chosen = pick({})
    assert chosen.delete("user/acme-key") is False
    chosen.write("user/acme-key", SecretValue("x"))
    assert chosen.delete("user/acme-key") is True
    assert fake.entries == {}


def test_size_limits() -> None:
    windows = Keychain(FakeBackend(), WINDOWS, "Windows Credential Manager")
    assert windows.max_bytes == 2560
    assert windows.fits("x" * 1280)
    assert not windows.fits("x" * 1281)
    assert windows.fits("\U0001f511" * 640)
    assert not windows.fits("\U0001f511" * 641)
    other = Keychain(FakeBackend(), FAKE, "a test")
    assert other.max_bytes == MAX_BYTES
    assert other.fits("x" * MAX_BYTES)
    assert not other.fits("x" * (MAX_BYTES + 1))


def test_keyrings_config_file_is_where_keyring_reads_it() -> None:
    from keyring.util import platform_

    assert ORIGINAL_KEYRING_CONFIG() == str(platform_.config_root() / "keyringrc.cfg")
