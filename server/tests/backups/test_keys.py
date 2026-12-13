"""keys.py: where a backup's passphrase comes from (--passphrase-stdin, the secrets store, the
hidden prompt), each way it's refused, and which keys encrypt or decrypt a backup. The real
keychain is never opened: there's none here, as on a headless server."""

import getpass
import io
import os
import sys
import warnings
from collections.abc import Callable
from pathlib import Path

import pytest

from horkos.backups.age import HEADER
from horkos.backups.encrypt import Keys
from horkos.backups.errors import BackupError
from horkos.backups.keys import for_decrypting, for_encrypting, passphrase
from horkos.secrets import SecretValue, backends, keychain

PROJECT = "acme-0a1b2c"
VARIABLE = "HORKOS_SECRET_BACKUP_PASSPHRASE"


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch: pytest.MonkeyPatch) -> None:
    """No keychain and no HORKOS_SECRET_ variable: the secrets store has nothing."""
    for name in list(os.environ):
        if name.upper().startswith(("HORKOS_SECRET_", "PYTHON_KEYRING_BACKEND")):
            monkeypatch.delenv(name)
    monkeypatch.setattr(keychain, "ALLOWED", {})
    monkeypatch.setattr(backends, "ALLOWED", {})
    monkeypatch.setattr(backends, "ADMITTED_FOR_TESTS", {})


@pytest.fixture
def words() -> str:
    return "pp-" + os.urandom(10).hex()


def answers(*typed: str) -> tuple[Callable[[str], str], list[str]]:
    queue, asked = list(typed), list[str]()

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return queue.pop(0)

    return ask, asked


def refused(match: str, **options: object) -> BackupError:
    with pytest.raises(BackupError, match=match) as caught:
        passphrase(PROJECT, **options)  # pyright: ignore[reportArgumentType]
    assert caught.value.code == "backup.passphrase-refused"
    assert caught.value.what.endswith("Nothing was changed.")
    assert "horkos secret set backup-passphrase" in caught.value.fix
    return caught.value


@pytest.mark.parametrize("ending", ["\n", "\r\n", ""])
def test_stdin_gives_one_line_without_its_ending(words: str, ending: str) -> None:
    piped = io.StringIO(f"{words}{ending}second line\n")
    found = passphrase(PROJECT, True, twice=True, stdin=piped)
    assert found.reveal() == (words + "second line" if not ending else words)


def test_stdin_wins_over_the_secrets_store(words: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VARIABLE, "stored")
    assert passphrase(PROJECT, True, twice=False, stdin=io.StringIO(words)).reveal() == words


def test_stdin_from_a_terminal_is_refused(words: str) -> None:
    refused("reads from a pipe, and here it's a terminal", use_stdin=True, twice=True,
            stdin=Terminal(words))  # fmt: skip


def test_an_empty_line_on_stdin_is_refused() -> None:
    refused("The passphrase is empty", use_stdin=True, twice=True, stdin=io.StringIO("\n"))


def test_the_secrets_store_answers_before_any_prompt(
    words: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(VARIABLE, words)
    ask, asked = answers()
    assert passphrase(PROJECT, False, twice=True, stdin=Terminal(), ask=ask).reveal() == words
    assert passphrase(None, False, twice=False, stdin=io.StringIO()).reveal() == words
    assert asked == []


def test_the_hidden_prompt_asks_twice_to_encrypt(words: str) -> None:
    ask, asked = answers(words, words)
    found = passphrase(PROJECT, False, twice=True, stdin=Terminal(), ask=ask)
    assert found == SecretValue(words)
    assert asked == ["Passphrase for the backup (hidden): ", "Again, to confirm (hidden): "]


def test_the_hidden_prompt_asks_once_to_decrypt(words: str) -> None:
    ask, asked = answers(words)
    assert passphrase(PROJECT, False, twice=False, stdin=Terminal(), ask=ask).reveal() == words
    assert asked == ["Passphrase for the backup (hidden): "]


def test_getpass_is_the_default_prompt(words: str, monkeypatch: pytest.MonkeyPatch) -> None:
    ask, asked = answers(words, words)
    monkeypatch.setattr(getpass, "getpass", ask)
    assert passphrase(PROJECT, False, twice=True, stdin=Terminal()).reveal() == words
    assert len(asked) == 2


def test_two_different_passphrases_are_refused(words: str) -> None:
    ask, _ = answers(words, words + "x")
    refused("The two passphrases differ", use_stdin=False, twice=True, stdin=Terminal(), ask=ask)


def test_an_empty_passphrase_at_the_prompt_is_refused() -> None:
    ask, _ = answers("", "")
    refused("The passphrase is empty", use_stdin=False, twice=True, stdin=Terminal(), ask=ask)


def test_a_terminal_that_cant_hide_input_is_refused_before_reading() -> None:
    read: list[bool] = []

    def echoing(prompt: str) -> str:
        warnings.warn("Can not control echo on the terminal.", getpass.GetPassWarning, 2)
        read.append(True)  # getpass would now read with echo on: this must not run.
        return "typed"

    refused("can't hide what you type", use_stdin=False, twice=False, stdin=Terminal(),
            ask=echoing)  # fmt: skip
    assert read == []


def test_closed_input_at_the_prompt_is_refused() -> None:
    def closed(prompt: str) -> str:
        raise EOFError

    refused("The input closed before a passphrase", use_stdin=False, twice=False,
            stdin=Terminal(), ask=closed)  # fmt: skip


def test_no_terminal_and_nothing_stored_is_refused() -> None:
    ask, asked = answers("never")
    refused("there's no terminal to ask on", use_stdin=False, twice=True, stdin=io.StringIO(),
            ask=ask)  # fmt: skip
    assert asked == []


def test_encrypt_and_to_together_are_refused() -> None:
    with pytest.raises(BackupError, match="--encrypt and --to can't be used together") as caught:
        for_encrypting(PROJECT, True, ("age1abc",), False, ())
    assert caught.value.code == "backup.failed"


@pytest.mark.parametrize(
    ("encrypt", "to", "use_stdin", "configured", "expected"),
    [
        (False, (), False, (), None),
        (False, ("age1to",), False, ("age1conf",), Keys(recipients=("age1to",))),
        (False, ("age1to",), True, (), Keys(recipients=("age1to",))),
        (False, (), False, ("age1conf",), Keys(recipients=("age1conf",))),
    ],
    ids=["plain", "to-wins", "to-with-stdin", "configured"],
)
def test_which_public_keys_encrypt(
    encrypt: bool, to: tuple[str, ...], use_stdin: bool, configured: tuple[str, ...],
    expected: Keys | None,
) -> None:  # fmt: skip
    assert for_encrypting(PROJECT, encrypt, to, use_stdin, configured) == expected


@pytest.mark.parametrize("encrypt", [True, False], ids=["encrypt", "stdin-alone"])
def test_a_passphrase_encrypts_with_encrypt_or_stdin_alone(
    words: str, encrypt: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO(words + "\n"))
    keys = for_encrypting(PROJECT, encrypt, (), True, ("age1conf",))
    assert keys == Keys(passphrase=SecretValue(words))


def test_encrypt_takes_the_stored_passphrase(words: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(VARIABLE, words)
    assert for_encrypting(PROJECT, True, (), False, ()) == Keys(passphrase=SecretValue(words))


def test_decrypting_reads_the_header(
    tmp_path: Path, words: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(VARIABLE, words)
    (tmp_path / "pass.age").write_bytes(HEADER + b"-> scrypt c2FsdA 18\n")
    (tmp_path / "keys.age").write_bytes(HEADER + b"-> X25519 c29tZQ\n")
    (tmp_path / "plain").write_bytes(b"\x1f\x8b not age")
    identity = (tmp_path / "key.txt",)
    assert for_decrypting(tmp_path / "pass.age", PROJECT, identity, False) == Keys(
        passphrase=SecretValue(words)
    )
    assert for_decrypting(tmp_path / "keys.age", PROJECT, identity, False) == Keys(
        identities=identity
    )
    assert for_decrypting(tmp_path / "keys.age", PROJECT, (), False) is None
    assert for_decrypting(tmp_path / "plain", PROJECT, identity, True) is None
    assert for_decrypting(tmp_path / "missing", PROJECT, identity, True) is None
    assert for_decrypting(tmp_path, PROJECT, identity, True) is None
