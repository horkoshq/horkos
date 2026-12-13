"""token_file.py: the token file is written atomically and owner-only, and read only when safe."""

import os
import stat
import sys
from pathlib import Path

import pytest

from horkos.access import (
    CantWriteToken,
    TokenMalformed,
    TokenMissing,
    TokenUnreadable,
    TokenUnsafe,
    new_access_token,
    read_token,
    remove_token,
    token_file,
    token_path,
    write_token,
)

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes and owners")


def test_the_file_holds_the_token_and_a_newline(tmp_path: Path) -> None:
    """So `cat` works in a script, and nothing else is in it."""
    token = new_access_token()
    path = write_token(tmp_path, token)
    assert path == tmp_path / "access-token" == token_path(tmp_path)
    assert path.read_bytes() == f"{token}\n".encode()
    assert read_token(tmp_path) == token
    assert [each.name for each in tmp_path.iterdir()] == ["access-token"]  # No temporary left.


@POSIX_ONLY
def test_the_file_is_0600_and_yours(tmp_path: Path) -> None:
    """Another user on this machine must never read the token."""
    os.umask(old := os.umask(0))  # Whatever the umask, the file is born 0600.
    try:
        path = write_token(tmp_path, new_access_token())
    finally:
        os.umask(old)
    found = path.stat()
    assert sys.platform != "win32"  # For the type checker: os.geteuid is POSIX only.
    assert stat.S_IMODE(found.st_mode) == 0o600
    assert found.st_uid == os.geteuid()


def test_a_new_write_replaces_the_old_token(tmp_path: Path) -> None:
    """A crash leaves a token behind; the next start replaces it."""
    write_token(tmp_path, old := new_access_token())
    write_token(tmp_path, new := new_access_token())
    assert read_token(tmp_path) == new != old


@POSIX_ONLY
def test_a_file_others_can_read_is_refused_by_the_reader(tmp_path: Path) -> None:
    """Someone else may have read it, or put their own token there: never use it."""
    path = write_token(tmp_path, new_access_token())
    path.chmod(0o644)
    with pytest.raises(TokenUnsafe) as caught:
        read_token(tmp_path)
    assert caught.value.code == "client.token-unsafe"
    assert "mode is 0644" in caught.value.what
    assert f"chmod 600 {path}" in caught.value.fix


@POSIX_ONLY
def test_a_link_is_refused(tmp_path: Path) -> None:
    """A planted link could point the CLI at a token of someone else's choosing."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (tmp_path / "access-token").symlink_to(write_token(elsewhere, new_access_token()))
    with pytest.raises(TokenUnsafe, match="it's a link"):
        read_token(tmp_path)


def test_a_missing_file_says_to_start_the_server(tmp_path: Path) -> None:
    with pytest.raises(TokenMissing) as caught:
        read_token(tmp_path)
    assert caught.value.code == "client.token-missing"
    assert "horkos serve" in caught.value.fix


def test_a_malformed_file_is_refused(tmp_path: Path) -> None:
    write_token(tmp_path, new_access_token())
    token_path(tmp_path).write_text("not a token\n", encoding="utf-8")
    token_path(tmp_path).chmod(0o600)
    with pytest.raises(TokenMalformed):
        read_token(tmp_path)


def test_an_unreadable_file_says_why(tmp_path: Path) -> None:
    token_path(tmp_path).mkdir()  # A folder in its place can't be opened as a file.
    with pytest.raises((TokenUnreadable, TokenUnsafe)) as caught:
        read_token(tmp_path)
    assert str(token_path(tmp_path)) in caught.value.what


def test_a_folder_that_cant_be_written_is_cant_write_token(tmp_path: Path) -> None:
    """The server refuses to listen rather than run with no token file."""
    with pytest.raises(CantWriteToken) as caught:
        write_token(tmp_path / "missing", new_access_token())
    assert caught.value.code == "auth.cant-write-token"
    assert str(tmp_path / "missing" / "access-token") in caught.value.what


@POSIX_ONLY
def test_a_file_that_isnt_owner_only_afterwards_is_cant_write_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If the file ends up readable by others, the server stops before listening."""

    def open_to_others(found: os.stat_result) -> str:
        return "its mode is 0644"

    monkeypatch.setattr(token_file, "unsafe_mode", open_to_others)
    with pytest.raises(CantWriteToken, match="its mode is 0644"):
        write_token(tmp_path, new_access_token())


def test_on_windows_the_folder_must_be_in_your_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows has no 0600: the file inherits its folder's protection, your profile's."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(token_file, "standard_root", lambda: home / "AppData")
    assert token_file.unsafe_folder(home / "state", home) is None
    outside = tmp_path / "shared"
    outside.mkdir()
    assert "outside your user profile" in str(token_file.unsafe_folder(outside, home))
    monkeypatch.setattr(token_file.Path, "home", lambda: home)
    with pytest.raises(CantWriteToken, match="outside your user profile"):
        write_token(outside, new_access_token(), platform="win32")
    write_token(home, token := new_access_token(), platform="win32")
    assert read_token(home, platform="win32") == token
    with pytest.raises(TokenUnsafe, match="outside your user profile"):
        read_token(outside, platform="win32")


def test_remove_is_quiet_when_the_file_is_gone(tmp_path: Path) -> None:
    write_token(tmp_path, new_access_token())
    remove_token(tmp_path)
    remove_token(tmp_path)
    assert not token_path(tmp_path).exists()


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="POSIX, not root")
def test_a_file_you_cant_open_says_why(tmp_path: Path) -> None:
    """Run as another user than the server's: the message says so, not that the file is gone."""
    write_token(tmp_path, new_access_token())
    token_path(tmp_path).chmod(0)
    try:
        with pytest.raises(TokenUnreadable) as caught:
            read_token(tmp_path)
    finally:
        token_path(tmp_path).chmod(0o600)
    assert "Permission denied" in caught.value.what
    assert caught.value.fix.startswith("check that you run the CLI as the user")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX owners")
def test_a_file_another_user_owns_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Someone else's file in your folder could hold their token: it's never sent."""
    write_token(tmp_path, new_access_token())
    monkeypatch.setattr(os, "geteuid", lambda: token_path(tmp_path).stat().st_uid + 1)
    with pytest.raises(TokenUnsafe, match="another user owns it"):
        read_token(tmp_path)
