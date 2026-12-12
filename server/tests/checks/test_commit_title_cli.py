"""`horkos check commit-title` in throwaway git repositories that hold the real commit rules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from horkos.checks.commit_rules import COMMIT_RULES
from horkos.checks.commit_title_cli import shell_quoted
from horkos.cli import app

if TYPE_CHECKING:
    from conftest import Repo

runner = CliRunner()
REPO_ROOT = Path(__file__).resolve().parents[3]
HINT = 'fix: see "Commits" in CONTRIBUTING.md; the rules are in .horkos/commits.toml.\n'


@pytest.fixture
def rules_repo(repo: Repo) -> Repo:
    repo.write(COMMIT_RULES.as_posix(), (REPO_ROOT / COMMIT_RULES).read_bytes())
    return repo


def horkos(*args: str, stdin: str | None = None) -> tuple[int, str, str]:
    result = runner.invoke(app, ["check", "commit-title", *args], input=stdin)
    return result.exit_code, result.stdout, result.stderr


def test_a_good_title_passes(rules_repo: Repo) -> None:
    assert horkos("feat(web): add the queue board") == (
        0,
        "The PR title follows the commit rules: feat(web): add the queue board\n",
        "",
    )


def test_a_bad_title_lists_each_problem_and_the_fix(rules_repo: Repo) -> None:
    code, out, err = horkos("Feat: Added stuff.")
    assert code == 1
    assert out == (
        '✗ type        unknown type "Feat" (types are lowercase); allowed: feat, fix, docs, '
        "refactor, perf, test, build, ci, chore, revert\n"
        '✗ lowercase   the description starts with a capital "A"; start it in lowercase\n'
        "✗ period      the description ends with a full stop; remove it\n"
    )
    assert err == (
        "error: 3 problems in the PR title: Feat: Added stuff.\n"
        "fix: use a title such as: feat: added stuff\n"
        "fix: rename the pull request: gh pr edit --title 'feat: added stuff'\n" + HINT
    )


def test_one_problem_is_singular_and_the_pr_number_is_used(rules_repo: Repo) -> None:
    code, _, err = horkos("fix: tidy up.", "--pr", "19")
    assert code == 1
    assert err.startswith("error: 1 problem in the PR title: fix: tidy up.\n")
    assert "gh pr edit 19 --title 'fix: tidy up'\n" in err


def test_the_fix_quotes_the_title_for_the_shell_of_this_system(rules_repo: Repo) -> None:
    _, _, err = horkos('fix: show "$HOME" and `x` and \\.')
    quoted = shell_quoted('fix: show "$HOME" and `x` and \\')
    if quoted is None:  # Windows: no PowerShell spelling keeps the double quotes.
        fallback = (
            "fix: rename the pull request to the title above, on its page or with gh pr edit."
        )
        assert f"{fallback}\n" in err
        assert "--title" not in err
    else:
        assert f"gh pr edit --title {quoted}\n" in err
    _, _, err = horkos("feat(Web)!: don't stop")
    apostrophe = shell_quoted("feat(web)!: don't stop")
    assert f"gh pr edit --title {apostrophe}\n" in err


def test_placeholders_and_a_long_fix_get_their_own_lines(rules_repo: Repo) -> None:
    _, _, err = horkos("Add thing")
    assert "fix: replace each <placeholder> with a value the rules allow.\n" in err
    _, _, err = horkos("feat: " + "a" * 80)
    assert "fix: shorten the description to fit 72 characters.\n" in err
    _, _, err = horkos("fix: escape <tag>.")
    assert "placeholder" not in err


def test_stdin_reads_the_first_line(rules_repo: Repo) -> None:
    assert horkos("--stdin", stdin="\nci: check PR titles\nmore\n")[0] == 0
    code, _, err = horkos("--stdin", stdin="Ci: Check PR titles.")
    assert code == 1
    assert "error: 3 problems in the PR title: Ci: Check PR titles.\n" in err


def test_control_characters_never_reach_the_output(rules_repo: Repo) -> None:
    code, out, err = horkos("--stdin", stdin="Feat: \x1b]0;pwned\x07Add ‮it.\r\n")
    assert code == 1
    for text in (out, err):
        assert "\x1b" not in text
        assert "\x07" not in text
        assert "‮" not in text
    assert "error: 2 problems in the PR title: Feat: ]0;pwnedAdd it.\n" in err


def test_commit_exemptions_apply_only_with_kind_commit(rules_repo: Repo) -> None:
    title = "fixup! feat: add the queue board"
    assert horkos(title, "--kind", "commit") == (
        0,
        f"Exempt from the commit rules (exempt-commit-patterns): {title}\n",
        "",
    )
    assert horkos(title)[0] == 1
    assert horkos(title, "--kind", "pr")[0] == 1


def test_a_failing_commit_points_at_the_saved_message(rules_repo: Repo) -> None:
    code, _, err = horkos("Add thing.", "--kind", "commit")
    assert code == 1
    assert "error: 3 problems in the commit header: Add thing.\n" in err
    assert "fix: reword the commit: git commit --amend, or git rebase -i for an older one.\n" in err
    assert "gh pr edit" not in err


# --message-file


MESSAGE = (
    "Add thing.\n"
    "\n"
    "# Please enter the commit message for your changes.\n"
    "# ------------------------ >8 ------------------------\n"
    "feat: this line is in the diff, not the message\n"
)


def test_a_message_file_is_read_as_git_reads_it(rules_repo: Repo, tmp_path: Path) -> None:
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text("# comment\n\nfeat: add the queue board\n\nbody\n", encoding="utf-8")
    assert horkos("--kind", "commit", "--message-file", str(path))[0] == 0
    path.write_text(MESSAGE, encoding="utf-8")
    code, _, err = horkos("--kind", "commit", "--message-file", str(path))
    assert code == 1
    assert "problems in the commit header: Add thing.\n" in err
    assert "git keeps your message in .git/COMMIT_EDITMSG.\n" in err


def test_a_relative_message_file_is_found_from_the_repository_root(
    rules_repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    rules_repo.write(".git/COMMIT_EDITMSG", "fix: x\n")
    subdirectory = rules_repo.root / "server"
    subdirectory.mkdir()
    monkeypatch.chdir(subdirectory)
    assert horkos("--kind", "commit", "--message-file", ".git/COMMIT_EDITMSG")[0] == 0


def test_a_message_with_only_comments_passes_as_git_refuses_it(
    rules_repo: Repo, tmp_path: Path
) -> None:
    path = tmp_path / "msg"
    path.write_text("# nothing but comments\n\n", encoding="utf-8")
    assert horkos("--message-file", str(path)) == (
        0,
        "The message is empty; git refuses an empty message itself.\n",
        "",
    )


@pytest.mark.parametrize(("setting", "code"), [(";", 1), ("auto", 0)])
def test_the_comment_character_follows_git_config(
    rules_repo: Repo, tmp_path: Path, setting: str, code: int
) -> None:
    rules_repo.git("config", "core.commentChar", setting)
    path = tmp_path / "msg"
    path.write_text("# Fix: X.\nfix: y\n", encoding="utf-8")
    # With ";", the header is "# Fix: X.", which has no type. With "auto", git uses "#".
    assert horkos("--message-file", str(path))[0] == code


def test_a_missing_message_file_is_a_usage_error(rules_repo: Repo) -> None:
    code, _, err = horkos("--message-file", "no-such-file")
    assert code == 2
    assert err.startswith("error: no message file at no-such-file\n")


def test_an_unreadable_message_file_is_a_usage_error(
    rules_repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "msg"
    path.write_text("fix: x\n", encoding="utf-8")

    def refuse(self: Path) -> bytes:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "read_bytes", refuse)
    code, _, err = horkos("--message-file", str(path))
    assert code == 2
    assert "can't read the message file" in err
    assert "Permission denied" in err


# Usage, config and environment errors.


@pytest.mark.parametrize(
    ("args", "named"),
    [
        ((), ""),
        (("fix: x", "--stdin"), ", not a title and --stdin"),
        (("--stdin", "--message-file", "m"), ", not --stdin and --message-file"),
    ],
)
def test_exactly_one_source_is_required(
    rules_repo: Repo, args: tuple[str, ...], named: str
) -> None:
    code, out, err = horkos(*args, stdin="")
    assert (code, out) == (2, "")
    assert err.startswith(
        f"error: give exactly one of a title, --stdin and --message-file{named}\n"
    )


def test_a_pr_number_must_be_positive(rules_repo: Repo) -> None:
    assert horkos("fix: x", "--pr", "0")[0] == 2


def test_json_and_github_together_are_refused(rules_repo: Repo) -> None:
    code, _, err = horkos("fix: x", "--json", "--format", "github")
    assert code == 2
    assert "--json and --format github can't be used together." in err


def test_a_missing_rules_file_exits_3(repo: Repo) -> None:
    code, _, err = horkos("fix: x")
    assert code == 3
    assert err.startswith("error: can't read .horkos/commits.toml: ")


def test_a_malformed_rules_file_exits_3_and_names_the_key(rules_repo: Repo) -> None:
    text = (REPO_ROOT / COMMIT_RULES).read_text(encoding="utf-8")
    rules_repo.write(COMMIT_RULES.as_posix(), text.replace("max-length = 72", "max-length = 0"))
    code, _, err = horkos("fix: x")
    assert code == 3
    assert err.startswith("error: .horkos/commits.toml: header.max-length must be a whole number")


def test_outside_a_repository_it_exits_1(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.chdir(tmp_path)
    code, _, err = horkos("fix: x")
    assert code == 1
    assert err.startswith("error: not inside a git repository")


# --json


def test_json_for_a_pass(rules_repo: Repo) -> None:
    code, out, _ = horkos("fix(web): x", "--json")
    assert code == 0
    assert json.loads(out) == {
        "command": "check commit-title",
        "ok": True,
        "items": [],
        "summary": "The PR title follows the commit rules: fix(web): x",
        "title": "fix(web): x",
        "kind": "pr",
        "exempt": False,
        "length": 11,
        "limit": 72,
    }


def test_json_for_a_failure(rules_repo: Repo) -> None:
    code, out, _ = horkos("Fix: X.\x1b", "--json", "--pr", "4")
    assert code == 1
    document = json.loads(out)
    assert document["ok"] is False
    assert [item["rule"] for item in document["items"]] == ["type", "lowercase", "period"]
    assert all(item["tone"] == "danger" for item in document["items"])
    assert document["title"] == "Fix: X."
    assert document["fixed"] == "fix: x"
    assert "rename the pull request: gh pr edit 4 --title 'fix: x'" in document["fix"]


def test_json_for_an_exempt_commit(rules_repo: Repo) -> None:
    code, out, _ = horkos('Revert "fix: x"', "--kind", "commit", "--json")
    assert code == 0
    document = json.loads(out)
    assert (document["ok"], document["exempt"], document["kind"]) == (True, True, "commit")


# --format github


def test_github_format_for_a_pass(rules_repo: Repo) -> None:
    assert horkos("--stdin", "--format", "github", stdin="ci: check PR titles\n") == (
        0,
        "The PR title follows the commit rules: ci: check PR titles\n",
        "",
    )


def test_github_format_annotates_each_problem(rules_repo: Repo) -> None:
    code, out, err = horkos(
        "--stdin", "--format", "github", "--pr", "19", stdin="Ci: Check PR titles."
    )
    assert (code, err) == (1, "")
    assert out == (
        '::error title=PR title::unknown type "Ci" (types are lowercase); allowed: feat, fix, '
        "docs, refactor, perf, test, build, ci, chore, revert\n"
        '::error title=PR title::the description starts with a capital "C"; start it in '
        "lowercase\n"
        "::error title=PR title::the description ends with a full stop; remove it\n"
        "3 problems in the PR title: Ci: Check PR titles.\n"
        "Fix: use a title such as: ci: check PR titles\n"
        "Fix: rename the pull request: gh pr edit 19 --title 'ci: check PR titles'\n"
        'Fix: see "Commits" in CONTRIBUTING.md; the rules are in .horkos/commits.toml.\n'
    )


def test_github_format_can_not_be_forged_by_the_title(rules_repo: Repo) -> None:
    title = "x%25\n::error::forged\r\n::stop-commands::t: 100% sure"
    code, out, _ = horkos("--stdin", "--format", "github", "--kind", "commit", stdin=title)
    assert code == 1
    for line in out.splitlines():
        assert line.startswith(("::error title=Commit title::", "1 problem", "Fix: ")), line
    assert "%25" in out
    code, out, _ = horkos("--format", "github", "fix: \x1b[2K%0A::error::forged")
    assert code == 0
    assert out.splitlines() == ["The PR title follows the commit rules: fix: [2K%0A::error::forged"]
