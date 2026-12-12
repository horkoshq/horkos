from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from horkos.checks.generated import (
    Command,
    Entry,
    GeneratedListError,
    is_exempt,
    load_entries,
    parse_command,
    parse_entries,
)

if TYPE_CHECKING:
    from conftest import Repo


def test_comments_and_blank_lines_are_ignored() -> None:
    text = "# header\n\n   \n  # indented comment\nserver/uv.lock | uv lock\n"
    assert parse_entries(text) == [Entry(5, "server/uv.lock", "uv lock")]


def test_strips_whitespace_and_accepts_crlf() -> None:
    assert parse_entries("  **/gen.json  |  make gen  \r\n") == [
        Entry(1, "**/gen.json", "make gen")
    ]


def test_every_line_of_a_crlf_file_parses() -> None:
    text = "# header\r\na.lock | gen a\r\n\r\nin/b.lock | in sub: gen b\r\n"
    assert parse_entries(text) == [
        Entry(2, "a.lock", "gen a"),
        Entry(4, "in/b.lock", "in sub: gen b"),
    ]


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("server/uv.lock uv lock", "expected '<glob> | <command>'"),
        ("server/uv.lock|uv lock", "expected '<glob> | <command>'"),
        (" | uv lock", "the glob is empty"),
        ("server/uv.lock | ", "the command is empty"),
        ("/etc/passwd | true", "the glob must be relative to the repository root"),
        ("C:/x.lock | true", "the glob must be relative to the repository root"),
        ("server\\uv.lock | true", "the glob must be relative to the repository root"),
        ("../outside.lock | true", "the glob must not contain '..'"),
        ("server/../x.lock | true", "the glob must not contain '..'"),
        ("a.lock | gen --out a.lock | tee log", "shell operators are not allowed: |"),
        ("a.lock | cd desktop && cargo update", "shell operators are not allowed: &"),
        ("a.lock | gen; gen", "shell operators are not allowed: ;"),
        ("a.lock | gen > a.lock", "shell operators are not allowed: >"),
        ("a.lock | gen < in.txt", "shell operators are not allowed: <"),
        ("a.lock | gen $(date)", "shell operators are not allowed: $"),
        ("a.lock | gen `date`", "shell operators are not allowed: `"),
        ("a.lock | gen 'unclosed", "the command can't be split into arguments"),
        ("a.lock | in desktop cargo update", "expected 'in <directory>: <program>"),
        ("a.lock | in desktop:", "expected 'in <directory>: <program>"),
        ("a.lock | in : cargo update", "expected 'in <directory>: <program>"),
        ("a.lock | in ../x: gen", "the directory must not contain '..'"),
        ("a.lock | in /tmp: gen", "the directory must be relative to the repository root"),
        ("a.lock | in C:\\\\x: gen", "the directory must be relative to the repository root"),
        ("a.lock | ''", "the command is empty"),
    ],
)
def test_malformed_lines_name_the_line_number(line: str, reason: str) -> None:
    with pytest.raises(GeneratedListError) as caught:
        parse_entries(f"# header\n\n{line}\n")
    assert str(caught.value).startswith(".horkos/generated.txt:3: ")
    assert reason in str(caught.value)


def test_cd_and_chain_points_at_the_directory_form() -> None:
    with pytest.raises(GeneratedListError, match="start the command with 'in <directory>:'"):
        parse_entries("a.lock | cd desktop && cargo update\n")


def test_operators_are_refused_even_when_quoted() -> None:
    # No shell reads the command, so a quoted operator would reach the program as written.
    with pytest.raises(GeneratedListError, match="shell operators are not allowed: >"):
        parse_entries("a.lock | gen '>' a.lock\n")


def test_commands_split_into_arguments_with_shell_quoting() -> None:
    assert parse_command("uv run --no-project python scripts/copy-design-data.py") == Command(
        ("uv", "run", "--no-project", "python", "scripts/copy-design-data.py")
    )
    assert parse_command("gen 'two words' \"and more\"") == Command(
        ("gen", "two words", "and more")
    )


def test_quoted_windows_paths_keep_their_backslashes() -> None:
    assert parse_command("'C:\\Python\\python.exe' -V") == Command(("C:\\Python\\python.exe", "-V"))


def test_in_names_the_working_directory() -> None:
    command = "in desktop: cargo update --workspace --manifest-path src-tauri/Cargo.toml"
    assert parse_command(command) == Command(
        ("cargo", "update", "--workspace", "--manifest-path", "src-tauri/Cargo.toml"), "desktop"
    )
    assert parse_command("in web/app: pnpm install") == Command(("pnpm", "install"), "web/app")


def test_in_is_only_special_as_the_first_word() -> None:
    assert parse_command("gen in desktop:") == Command(("gen", "in", "desktop:"))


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
    repo.write(".horkos/generated.txt", "# c\nx.lock | true\n")
    assert load_entries(repo.root) == [Entry(2, "x.lock", "true")]


def test_load_rejects_invalid_utf8(repo: Repo) -> None:
    repo.write(".horkos/generated.txt", b"x.lock | echo \xff\n")
    with pytest.raises(GeneratedListError, match="not valid UTF-8"):
        load_entries(repo.root)
