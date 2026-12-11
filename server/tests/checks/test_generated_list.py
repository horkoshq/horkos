from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from gatehouse.checks.generated import (
    Entry,
    GeneratedListError,
    is_exempt,
    load_entries,
    parse_entries,
)

if TYPE_CHECKING:
    from conftest import Repo


def test_comments_and_blank_lines_are_ignored() -> None:
    text = "# header\n\n   \n  # indented comment\nserver/uv.lock | uv lock\n"
    assert parse_entries(text) == [Entry(5, "server/uv.lock", "uv lock")]


def test_splits_on_the_first_separator_only() -> None:
    text = "a.lock | gen --out a.lock | tee log\n"
    assert parse_entries(text) == [Entry(1, "a.lock", "gen --out a.lock | tee log")]


def test_strips_whitespace_and_accepts_crlf() -> None:
    assert parse_entries("  **/gen.json  |  make gen  \r\n") == [
        Entry(1, "**/gen.json", "make gen")
    ]


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("server/uv.lock uv lock", "expected '<glob> | <command>'"),
        ("server/uv.lock|uv lock", "expected '<glob> | <command>'"),
        (" | uv lock", "the glob is empty"),
        ("server/uv.lock | ", "the command is empty"),
        ("/etc/passwd | true", "must be relative to the repository root"),
        ("../outside.lock | true", "must not contain '..'"),
        ("server/../x.lock | true", "must not contain '..'"),
    ],
)
def test_malformed_lines_name_the_line_number(line: str, reason: str) -> None:
    with pytest.raises(GeneratedListError) as caught:
        parse_entries(f"# header\n\n{line}\n")
    assert str(caught.value).startswith(".gatehouse/generated.txt:3: ")
    assert reason in str(caught.value)


def test_dots_inside_a_name_are_allowed() -> None:
    assert parse_entries("a..b.lock | true\n") == [Entry(1, "a..b.lock", "true")]


def test_duplicate_globs_name_both_lines() -> None:
    with pytest.raises(
        GeneratedListError, match=r":4: the glob a\.lock is already listed on line 1"
    ):
        parse_entries("a.lock | one\nb.lock | two\n\na.lock | three\n")


def test_double_star_globs_exempt_files_at_any_depth() -> None:
    entries = parse_entries("**/Cargo.lock | cargo update --workspace\ngen/** | make gen\n")
    assert is_exempt("Cargo.lock", entries)
    assert is_exempt("desktop/src-tauri/Cargo.lock", entries)
    assert is_exempt("gen/a/b.json", entries)
    assert not is_exempt("gen.json", entries)
    assert not is_exempt("src/main.rs", entries)


def test_load_without_a_list_has_no_entries(repo: Repo) -> None:
    assert load_entries(repo.root) == []


def test_load_reads_the_list(repo: Repo) -> None:
    repo.write(".gatehouse/generated.txt", "# c\nx.lock | true\n")
    assert load_entries(repo.root) == [Entry(2, "x.lock", "true")]


def test_load_rejects_invalid_utf8(repo: Repo) -> None:
    repo.write(".gatehouse/generated.txt", b"x.lock | echo \xff\n")
    with pytest.raises(GeneratedListError, match="not valid UTF-8"):
        load_entries(repo.root)
