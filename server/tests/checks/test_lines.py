from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from gatehouse.checks.lines import (
    BINARY_SNIFF_BYTES,
    MAX_LINES,
    Violation,
    count_lines,
    find_violations,
    is_binary,
)

if TYPE_CHECKING:
    from conftest import Repo


def never_exempt(path: str) -> bool:
    return False


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"", 0),
        (b"\n", 1),
        (b"one", 1),
        (b"one\n", 1),
        (b"one\ntwo", 2),
        (b"one\ntwo\n", 2),
        (b"one\r\ntwo\r\n", 2),
        (b"one\r\ntwo", 2),
        ("café\nüber\n".encode("latin-1"), 2),
        ("café\nüber\n".encode(), 2),
    ],
)
def test_count_lines(data: bytes, expected: int) -> None:
    assert count_lines(data) == expected


def test_limit_is_500() -> None:
    assert MAX_LINES == 500


def test_is_binary_looks_only_at_the_first_bytes() -> None:
    assert is_binary(b"abc\0def")
    assert not is_binary(b"plain text\n")
    assert not is_binary(b"a" * BINARY_SNIFF_BYTES + b"\0")


def test_empty_file_passes(repo: Repo) -> None:
    repo.write("empty.txt", "")
    assert find_violations(repo.root, ["empty.txt"], never_exempt) == []


def test_exactly_500_lines_passes(repo: Repo) -> None:
    repo.write("at_limit.py", repo.lines_of(500))
    assert find_violations(repo.root, ["at_limit.py"], never_exempt) == []


def test_501_lines_fails(repo: Repo) -> None:
    repo.write("over.py", repo.lines_of(501))
    assert find_violations(repo.root, ["over.py"], never_exempt) == [Violation("over.py", 501)]


def test_missing_final_newline_counts_the_last_line(repo: Repo) -> None:
    repo.write("no_newline.txt", repo.lines_of(500) + "one more")
    assert find_violations(repo.root, ["no_newline.txt"], never_exempt) == [
        Violation("no_newline.txt", 501)
    ]


def test_crlf_line_endings_count_once(repo: Repo) -> None:
    repo.write("crlf.txt", repo.lines_of(501).replace("\n", "\r\n"))
    repo.write("crlf_ok.txt", repo.lines_of(500).replace("\n", "\r\n"))
    assert find_violations(repo.root, ["crlf.txt", "crlf_ok.txt"], never_exempt) == [
        Violation("crlf.txt", 501)
    ]


def test_binary_file_is_skipped(repo: Repo) -> None:
    repo.write("image.bin", b"\0" + b"\n" * 1000)
    assert find_violations(repo.root, ["image.bin"], never_exempt) == []


def test_exempt_files_are_skipped(repo: Repo) -> None:
    repo.write("gen.lock", repo.lines_of(600))
    assert find_violations(repo.root, ["gen.lock"], lambda path: path == "gen.lock") == []


def test_violations_are_sorted_by_path(repo: Repo) -> None:
    repo.write("b.txt", repo.lines_of(502))
    repo.write("a.txt", repo.lines_of(501))
    assert find_violations(repo.root, ["b.txt", "a.txt"], never_exempt) == [
        Violation("a.txt", 501),
        Violation("b.txt", 502),
    ]
