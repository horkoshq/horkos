"""Input that Windows produces and Linux rarely does, on every system.

- A UTF-8 byte order mark: Windows PowerShell 5.1 (`Set-Content -Encoding UTF8`) and older
  Notepad start files with one. Every file the checks read as config must read the same with it.
- A file another program holds open: Windows refuses to read it (a sharing violation). It must be
  an error with a fix, not a traceback.
- A path on a drive that doesn't exist, which the line-cap hook can be given.
- Typer's argument expansion, which Windows would otherwise apply to every argument.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from typer.testing import CliRunner

from horkos import cli
from horkos.checks import files, line_cap_hook
from horkos.checks.commit_rules import COMMIT_RULES, load_rules
from horkos.checks.files import CheckError, read_file, without_bom
from horkos.checks.generated import Entry, load_entries
from horkos.checks.hashes import file_digest, load_manifest
from horkos.checks.license_policy import LICENSE_POLICY, load_policy
from horkos.checks.terms import TERMS_CONFIG, load_config, parse_list

if TYPE_CHECKING:
    from conftest import Repo

BOM = b"\xef\xbb\xbf"
REPO_ROOT = Path(__file__).resolve().parents[3]
runner = CliRunner()


def test_without_bom_drops_only_a_leading_mark() -> None:
    assert without_bom(BOM + b"a" + BOM) == b"a" + BOM
    assert without_bom(b"plain") == b"plain"


def test_the_first_term_of_a_list_with_a_bom_still_matches() -> None:
    # Kept, the mark would sit in front of the first entry, which would then never match.
    [term] = parse_list(BOM + b"acme-internal\r\n")
    assert term.line == 1
    assert term.pattern.search("ships to acme-internal today")


@pytest.mark.parametrize(
    "config",
    [TERMS_CONFIG.as_posix(), COMMIT_RULES.as_posix(), LICENSE_POLICY.as_posix()],
)
def test_toml_config_with_a_bom_loads_like_without(repo: Repo, config: str) -> None:
    repo.write(config, BOM + (REPO_ROOT / config).read_bytes())
    loaders: dict[str, Any] = {
        TERMS_CONFIG.as_posix(): load_config,
        COMMIT_RULES.as_posix(): load_rules,
        LICENSE_POLICY.as_posix(): load_policy,
    }
    with_bom = loaders[config](repo.root)
    repo.write(config, (REPO_ROOT / config).read_bytes())
    assert with_bom == loaders[config](repo.root)


def test_a_generated_list_with_a_bom_keeps_its_first_glob(repo: Repo) -> None:
    repo.write(".horkos/generated.txt", BOM + b"a.lock | gen a\r\n")
    assert load_entries(repo.root) == [Entry(1, "a.lock", "gen a")]


def test_a_hash_manifest_with_a_bom_keeps_its_first_entry(repo: Repo) -> None:
    digest = hashlib.sha256(b"hello\n").hexdigest()
    repo.write("SHA256SUMS", BOM + f"{digest}  README.md\r\n".encode())
    [entry] = load_manifest(repo.root, "SHA256SUMS")
    assert (entry.path, entry.digest) == ("README.md", digest)


def test_a_commit_title_on_stdin_with_a_bom_is_read_without_it(repo: Repo) -> None:
    repo.write(COMMIT_RULES.as_posix(), (REPO_ROOT / COMMIT_RULES).read_bytes())
    result = runner.invoke(
        cli.app, ["check", "commit-title", "--stdin"], input=BOM + b"ci: check PR titles\r\n"
    )
    assert result.exit_code == 0, result.stderr


def refuse_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(*_: object, **__: object) -> bytes:
        raise PermissionError(13, "The process cannot access the file")

    monkeypatch.setattr(Path, "read_bytes", refused)
    monkeypatch.setattr(Path, "open", refused)


def test_a_file_that_cant_be_read_is_an_error_naming_it(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    refuse_reads(monkeypatch)
    expected = re.escape("can't read README.md: The process cannot access")
    with pytest.raises(CheckError, match=expected):
        read_file(repo.root / "README.md", "README.md")
    with pytest.raises(CheckError, match=expected):
        file_digest(repo.root / "README.md", "README.md")


def test_check_lines_reports_an_unreadable_file_with_a_fix(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    refuse_reads(monkeypatch)
    result = runner.invoke(cli.app, ["check", "lines", "README.md"])
    assert result.exit_code == 1
    assert "error: can't read README.md" in result.stderr
    assert "no other program holds it open" in result.stderr


def test_a_path_on_a_missing_drive_passes_the_line_cap_hook(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Z:\ on a machine without that drive: no folder of the path exists, not even its root.
    def no_folder(_: Path) -> bool:
        return False

    monkeypatch.setattr(Path, "is_dir", no_folder)
    payload = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(repo.root / "new" / "a.py"), "content": "x\n" * 600},
    }
    assert line_cap_hook.decide(json.dumps(payload), repo.root) == line_cap_hook.ALLOW


def test_the_console_script_turns_off_windows_argument_expansion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    def app(**options: object) -> None:
        calls.append(options)

    monkeypatch.setattr(cli, "app", app)
    cli.main()
    assert calls == [{"windows_expand_args": False}]


def test_a_git_refusal_keeps_its_own_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Git for Windows refuses a repository on a USB drive or network share owned by another
    # account. Calling that "not inside a git repository" would point at the wrong fix.
    def refused(cwd: Path, *args: str) -> bytes:
        raise CheckError("git rev-parse failed: fatal: detected dubious ownership in repository")

    monkeypatch.setattr(files, "run_git", refused)
    with pytest.raises(CheckError, match="detected dubious ownership"):
        files.repo_root(tmp_path)


def test_outside_any_repository_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    with pytest.raises(CheckError, match="not inside a git repository"):
        files.repo_root(tmp_path)
