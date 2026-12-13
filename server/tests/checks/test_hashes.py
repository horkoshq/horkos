from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from horkos.checks.files import UsageError
from horkos.checks.hashes import (
    Entry,
    ManifestError,
    ProblemKind,
    check_entries,
    find_unlisted,
    load_manifest,
    parse_manifest,
)
from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()

SVG = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
# Bytes that a text-mode read would change on Windows: a CRLF, a lone CR and a NUL.
BINARY = b"\x89PNG\r\n\x1a\n\x00\rend"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def horkos(*args: str) -> tuple[int, str, str]:
    result = runner.invoke(app, ["check", "hashes", *args])
    return result.exit_code, result.stdout, result.stderr


def export(repo: Repo) -> None:
    """Write a small exported folder, design/, with a README and a manifest of the rest."""
    repo.write("design/README.md", "# Design\n")
    repo.write("design/a/mark.svg", SVG)
    repo.write("design/b/icon.png", BINARY)
    repo.write(
        "design/SHA256SUMS",
        f"{sha(SVG)}  design/a/mark.svg\n{sha(BINARY)}  design/b/icon.png\n",
    )


# The parser.


def test_parse_reads_text_and_binary_mode_lines_and_lowercases_digests() -> None:
    digest = sha(SVG)
    text = f"{digest.upper()}  design/a.svg\n{digest} *design/b c.png\r\n"
    assert parse_manifest(text) == [
        Entry(digest, "design/a.svg", 1),
        Entry(digest, "design/b c.png", 2),
    ]


def test_parse_an_empty_manifest_has_no_entries() -> None:
    assert parse_manifest("") == []


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("", "expected '<sha256>  <path>'"),
        ("abc  design/a.svg", "expected '<sha256>  <path>'"),
        (f"{'0' * 64} design/a.svg", "expected '<sha256>  <path>'"),
        (f"{'0' * 64}\tdesign/a.svg", "expected '<sha256>  <path>'"),
        (f"\\{'0' * 64}  design/a\\nb.svg", "expected '<sha256>  <path>'"),
        (f"{'0' * 64}  design\\a.svg", "use / between directories"),
        (f"{'0' * 64}  /etc/passwd", "must be relative and normalised"),
        (f"{'0' * 64}  design/../server/x.py", "must be relative and normalised"),
        (f"{'0' * 64}  design/./a.svg", "must be relative and normalised"),
    ],
)
def test_parse_rejects_a_bad_line_with_its_number(line: str, reason: str) -> None:
    good = f"{sha(SVG)}  design/ok.svg"
    with pytest.raises(ManifestError, match=r"^line 2: ") as caught:
        parse_manifest(f"{good}\n{line}\n")
    assert reason in str(caught.value)


def test_parse_rejects_a_path_listed_twice() -> None:
    line = f"{sha(SVG)}  design/a.svg"
    with pytest.raises(ManifestError, match=r"line 2: design/a\.svg is already listed on line 1"):
        parse_manifest(f"{line}\n{line}\n")


def test_load_reports_a_missing_or_undecodable_manifest(tmp_path: Path) -> None:
    with pytest.raises(UsageError, match="no manifest at SUMS"):
        load_manifest(tmp_path, "SUMS")
    (tmp_path / "SUMS").write_bytes(b"\xff\xfe")
    with pytest.raises(ManifestError, match="SUMS is not UTF-8 text"):
        load_manifest(tmp_path, "SUMS")


# The checks, on files.


def test_check_entries_reads_bytes_so_line_endings_count(tmp_path: Path) -> None:
    (tmp_path / "a.bin").write_bytes(BINARY)
    (tmp_path / "b.txt").write_bytes(b"one\r\ntwo\n")
    entries = [Entry(sha(BINARY), "a.bin", 1), Entry(sha(b"one\ntwo\n"), "b.txt", 2)]
    [problem] = check_entries(tmp_path, entries)
    assert problem.kind is ProblemKind.MISMATCH
    assert (problem.path, problem.line) == ("b.txt", 2)
    assert problem.actual == sha(b"one\r\ntwo\n")


def test_check_entries_treats_a_directory_as_missing(tmp_path: Path) -> None:
    (tmp_path / "dir").mkdir()
    [problem] = check_entries(tmp_path, [Entry(sha(SVG), "dir", 1)])
    assert problem.kind is ProblemKind.MISSING


def test_find_unlisted_skips_the_manifest_the_readme_and_other_folders() -> None:
    files = ["design/README.md", "design/SUMS", "design/x.svg", "design/y.svg", "other/z.svg"]
    entries = [Entry(sha(SVG), "design/x.svg", 1)]
    problems = find_unlisted(files, "design", "design/SUMS", entries)
    assert [p.path for p in problems] == ["design/y.svg"]
    # A nested README.md must be listed: only the folder's own README is exempt.
    problems = find_unlisted(["design/sub/README.md"], "design", "design/SUMS", [])
    assert [p.path for p in problems] == ["design/sub/README.md"]


def test_find_unlisted_with_the_root_covers_every_file() -> None:
    problems = find_unlisted(["README.md", "SUMS", "a.svg"], "", "SUMS", [])
    assert [p.path for p in problems] == ["a.svg"]


# The command.


def test_hashes_passes_when_every_file_matches(repo: Repo) -> None:
    export(repo)
    code, out, _ = horkos("design/SHA256SUMS", "--complete", "design")
    assert code == 0
    assert out == (
        "Every file in design/SHA256SUMS matches "
        "(2 files listed, 2 match, no unlisted file under design).\n"
    )


def test_hashes_without_complete_ignores_unlisted_files(repo: Repo) -> None:
    export(repo)
    repo.write("design/extra.svg", SVG)
    code, out, _ = horkos("design/SHA256SUMS")
    assert code == 0
    assert out == "Every file in design/SHA256SUMS matches (2 files listed, 2 match).\n"


def test_hashes_reports_a_mismatch_after_a_one_byte_edit(repo: Repo) -> None:
    export(repo)
    edited = SVG.replace(b"<svg", b"<svG")
    repo.write("design/a/mark.svg", edited)
    code, out, err = horkos("design/SHA256SUMS", "--complete", "design")
    assert code == 1
    assert out.splitlines() == [
        f"\u2717 design/a/mark.svg: sha256 differs from design/SHA256SUMS line 1 "
        f"(listed {sha(SVG)}, actual {sha(edited)})",
    ]
    assert err.splitlines() == [
        "error: 1 file failed the hash check (2 files listed, 1 match).",
        "fix: restore each file from git, or export the design files again so that the manifest "
        "and the files match. Never edit an exported file by hand.",
    ]


def test_hashes_reports_missing_and_unlisted_files(repo: Repo) -> None:
    export(repo)
    (repo.root / "design/b/icon.png").unlink()
    repo.write("design/b/new.png", BINARY)
    code, out, err = horkos("design/SHA256SUMS", "--complete", "design")
    assert code == 1
    assert out.splitlines() == [
        "\u2717 design/b/icon.png: missing, but listed on design/SHA256SUMS line 2",
        "\u2717 design/b/new.png: not listed in design/SHA256SUMS",
    ]
    assert err.startswith("error: 2 files failed the hash check (2 files listed, 1 match).\n")


def test_hashes_format_github_annotates_each_problem(repo: Repo) -> None:
    export(repo)
    repo.write("design/a/mark.svg", b"changed")
    (repo.root / "design/b/icon.png").unlink()
    repo.write("design/new,1.svg", SVG)
    code, out, _ = horkos("design/SHA256SUMS", "--complete", "design", "--format", "github")
    assert code == 1
    lines = out.splitlines()
    assert lines[0].startswith("::error file=design/a/mark.svg,title=Hash mismatch::")
    assert lines[1] == (
        "::error file=design/SHA256SUMS,line=2,title=Listed file missing::"
        "design/b/icon.png: missing, but listed on design/SHA256SUMS line 2"
    )
    # The comma in the file name is escaped, so it cannot start another property.
    assert lines[2] == (
        "::error file=design/new%2C1.svg,title=File not in the manifest::"
        "design/new,1.svg: not listed in design/SHA256SUMS"
    )
    assert lines[3] == "3 files failed the hash check (2 files listed, 0 match)."


def test_hashes_format_github_passes_with_only_the_summary(repo: Repo) -> None:
    export(repo)
    code, out, err = horkos("design/SHA256SUMS", "--complete", "design", "--format", "github")
    assert (code, err) == (0, "")
    assert out == (
        "Every file in design/SHA256SUMS matches (2 files listed, 2 match, no unlisted file under "
        "design).\n"
    )


def test_hashes_resolves_paths_against_the_root_from_a_subdirectory(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `uv --directory server` runs the command in server/.
    export(repo)
    (repo.root / "server").mkdir()
    monkeypatch.chdir(repo.root / "server")
    code, out, _ = horkos("design/SHA256SUMS", "--complete", "design")
    assert code == 0, out


def test_hashes_complete_with_the_root_folder(repo: Repo) -> None:
    repo.write("SUMS", f"{sha(b'hello\n')}  README.md\n")
    code, out, _ = horkos("SUMS", "--complete", ".")
    assert code == 0, out


def test_hashes_with_a_bad_manifest_line_exits_3(repo: Repo) -> None:
    export(repo)
    repo.write("design/SHA256SUMS", f"{sha(SVG)}  design/a/mark.svg\nnot a line\n")
    code, out, err = horkos("design/SHA256SUMS")
    assert code == 3
    assert out == ""
    assert err == (
        "error: design/SHA256SUMS line 2: expected '<sha256>  <path>', got: 'not a line'\n"
        "fix: restore the manifest from git, or write it again with sha256sum.\n"
        + "code: check.bad-config\n"
    )


def test_hashes_with_a_missing_manifest_exits_2(repo: Repo) -> None:
    code, _, err = horkos("design/SHA256SUMS")
    assert code == 2
    assert err == (
        "error: no manifest at design/SHA256SUMS\n"
        "fix: give the path of an existing manifest, relative to the repository root.\n"
        + "code: check.bad-argument\n"
    )


def test_hashes_json_lists_each_problem(repo: Repo) -> None:
    export(repo)
    (repo.root / "design/b/icon.png").unlink()
    code, out, _ = horkos("design/SHA256SUMS", "--json")
    assert code == 1
    document = json.loads(out)
    assert document["ok"] is False
    assert document["items"] == [
        {
            "tone": "danger",
            "path": "design/b/icon.png",
            "problem": "missing",
            "line": 2,
            "expected": None,
            "actual": None,
        }
    ]


def test_hashes_refuses_json_with_format_github(repo: Repo) -> None:
    code, _, err = horkos("design/SHA256SUMS", "--json", "--format", "github")
    assert code == 2
    assert err.startswith("error: --json and --format github can't be used together.")


def test_hashes_outside_the_repository_exits_2(repo: Repo) -> None:
    code, _, err = horkos("../SHA256SUMS")
    assert code == 2
    assert "outside the repository" in err
