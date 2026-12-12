"""A `~` in the private term list's path means the same folder, whichever setting gave it.

Git Bash sets HOME to another folder than USERPROFILE, the home folder Windows reports, and git's
own `--type=path` expanded `~` from HOME. Here HOME and USERPROFILE always differ, so on Windows
these tests catch a source that expands from the wrong one.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from horkos.checks.terms import DEFAULT_CONFIG, expand_home, find_list


@pytest.fixture(autouse=True)
def two_homes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """HOME and USERPROFILE name different folders, and no real list or git config is read."""
    monkeypatch.delenv("HORKOS_PRIVATE_TERMS", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "posix-home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "windows-home"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    config = tmp_path / "gitconfig"
    config.write_text("[horkos]\n\tprivateTerms = ~/terms/list.txt\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))


HOME = Path("/users/me")


@pytest.mark.parametrize(
    ("value", "platform", "expected"),
    [
        ("~", "linux", HOME),
        ("~/list.txt", "linux", HOME / "list.txt"),
        ("~/a/b.txt", "darwin", HOME / "a" / "b.txt"),
        ("~\\list.txt", "win32", HOME / "list.txt"),
        ("~/list.txt", "win32", HOME / "list.txt"),
        # A backslash is part of a file name outside Windows, and `~user` is never expanded.
        ("~\\list.txt", "linux", Path("~\\list.txt")),
        ("~someone/list.txt", "linux", Path("~someone/list.txt")),
        ("lists/~/list.txt", "linux", Path("lists/~/list.txt")),
        ("/abs/list.txt", "linux", Path("/abs/list.txt")),
    ],
)
def test_expand_home(value: str, platform: str, expected: Path) -> None:
    assert expand_home(value, HOME, platform) == expected


def test_the_home_folder_is_the_one_the_system_reports() -> None:
    assert expand_home("~/list.txt") == Path.home() / "list.txt"


def test_every_setting_expands_to_the_same_folder(tmp_path: Path) -> None:
    expected = Path.home() / "terms" / "list.txt"
    environ = {"HORKOS_PRIVATE_TERMS": "~/terms/list.txt"}
    sources = [
        find_list("~/terms/list.txt", {}, DEFAULT_CONFIG, tmp_path),
        find_list(None, environ, DEFAULT_CONFIG, tmp_path),
        find_list(None, {}, DEFAULT_CONFIG, tmp_path),
    ]
    assert [source.setting if source else None for source in sources] == [
        "--list",
        "the HORKOS_PRIVATE_TERMS environment variable",
        "git config horkos.privateTerms",
    ]
    assert [source.path if source else None for source in sources] == [expected] * 3
