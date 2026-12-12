"""Tests for scripts/hooks/check_commit_msg.py, the commit-msg hook.

Each case feeds it a sample message and checks that it passes or fails. git runs in a throwaway
repository with no user or system config, so a merge in progress in your clone changes nothing.
Run them with `just hooks-test`.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOOKS = Path(__file__).resolve().parent.parent / "hooks"
sys.path.insert(0, str(HOOKS))

import check_commit_msg

SIGNED = "Signed-off-by: Jane Doe <jane@example.com>"

# Every case the hook's earlier bash tests had, by name: (expected result, message).
CASES: dict[str, tuple[str, str]] = {
    "signed off": ("pass", f"feat(server): add the queue endpoint\n\n{SIGNED}\n"),
    "not signed off": (
        "fail",
        "feat(server): add the queue endpoint\n\nAdds the endpoint the web UI polls.\n",
    ),
    "sign-off only in a comment line": ("fail", f"fix: keep the sort order\n\n# {SIGNED}\n"),
    "sign-off only in the diff below the scissors line": (
        "fail",
        "fix: keep the sort order\n\n"
        "# ------------------------ >8 ------------------------\n"
        "# Do not modify or remove the line above.\n"
        f"+{SIGNED}\n",
    ),
    "AI co-author": (
        "fail",
        f"fix: keep the sort order\n\n{SIGNED}\nCo-Authored-By: Claude <noreply@anthropic.com>\n",
    ),
    "AI co-author, lowercase trailer": (
        "fail",
        f"fix: keep the sort order\n\n{SIGNED}\n"
        "Co-authored-by: Cursor Agent <cursoragent@cursor.com>\n",
    ),
    "bot co-author": (
        "fail",
        f"fix: keep the sort order\n\n{SIGNED}\n"
        "Co-authored-by: Copilot <198982749+Copilot@users.noreply.github.com>\n",
    ),
    "human co-author": (
        "pass",
        f"fix: keep the sort order\n\n{SIGNED}\n"
        "Co-authored-by: John Roe <12345+jroe@users.noreply.github.com>\n",
    ),
    "Generated with line": (
        "fail",
        "fix: keep the sort order\n\n"
        "\U0001f916 Generated with [a coding tool](https://example.com)\n\n"
        f"{SIGNED}\n",
    ),
    "merge message": (
        "pass",
        "Merge branch 'fix/queue-board-sort-order' into main\n\n"
        "# Please enter a commit message to explain why this merge is necessary.\n",
    ),
    "revert message": (
        "pass",
        'Revert "fix: keep the sort order"\n\n'
        "This reverts commit 0123456789abcdef0123456789abcdef01234567.\n",
    ),
    "merge-like subject on a normal commit": ("fail", "Merge the two queue tables\n"),
    # Added with the port to Python.
    "signed off, with CRLF line endings": (
        "pass",
        f"fix: keep the sort order\r\n\r\n{SIGNED}\r\n",
    ),
    "scissors line with CRLF line endings": (
        "fail",
        "fix: keep the sort order\r\n\r\n"
        "# ------------------------ >8 ------------------------\r\n"
        f"+{SIGNED}\r\n",
    ),
    "revert subject without the body git writes": ("fail", 'Revert "fix: keep the sort order"\n'),
    "empty message, which git refuses itself": ("pass", "# only a comment\n\n"),
}


class GitRepo(unittest.TestCase):
    """Each test runs in a new repository, with git's user and system config out of reach."""

    def setUp(self) -> None:
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        env |= {
            "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / ".config"),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CEILING_DIRECTORIES": str(self.root.parent),
        }
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "--quiet")

    def git(self, *args: str) -> str:
        return subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    def problems(self, text: str) -> list[str]:
        message = check_commit_msg.clean_message(text, self.repo)
        return check_commit_msg.problems(message, ".git/COMMIT_EDITMSG", self.repo)


class TestCases(GitRepo):
    def test_every_case(self) -> None:
        for name, (want, text) in CASES.items():
            with self.subTest(name):
                found = self.problems(text)
                self.assertEqual("fail" if found else "pass", want, "\n".join(found))

    def test_a_merge_in_progress_needs_no_sign_off(self) -> None:
        text = "Combine the queue tables\n"
        self.assertTrue(self.problems(text))
        identity = ["-c", "user.name=T", "-c", "user.email=t@example.com"]
        commit = [*identity, "commit", "--quiet", "--allow-empty", "--no-verify", "-m", "base"]
        self.git(*commit)
        # MERGE_HEAD names the commit being merged, as `git merge` leaves it during a conflict.
        (self.repo / ".git" / "MERGE_HEAD").write_text(self.git("rev-parse", "HEAD"), "utf-8")
        self.assertEqual(self.problems(text), [])

    def test_the_messages_name_the_fix(self) -> None:
        found = self.problems(CASES["not signed off"][1])
        self.assertEqual(found[0], "commit-msg: the message has no Signed-off-by trailer.")
        self.assertIn("  you wrote, run `git commit -s -e -F .git/COMMIT_EDITMSG`.", found)
        found = self.problems(CASES["AI co-author"][1])
        self.assertEqual(
            found[:2],
            [
                "commit-msg: the message carries tool attribution. Remove these lines:",
                "  Co-Authored-By: Claude <noreply@anthropic.com>",
            ],
        )
        self.assertIn('  See "AI-assisted contributions" in CONTRIBUTING.md.', found)


class TestScript(GitRepo):
    """The script as the hook runs it: a separate Python process, given the message file."""

    def run_hook(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [sys.executable, str(HOOKS / "check_commit_msg.py"), *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def write(self, text: str) -> str:
        path = self.repo / "msg"
        path.write_bytes(text.encode("utf-8"))
        return str(path)

    def test_a_signed_off_message_exits_0(self) -> None:
        completed = self.run_hook(self.write(CASES["signed off"][1]))
        self.assertEqual((completed.returncode, completed.stderr), (0, ""))

    def test_a_message_with_both_problems_exits_1_and_names_both(self) -> None:
        text = "fix: x\n\nCo-authored-by: Copilot <1+Copilot@users.noreply.github.com>\n"
        completed = self.run_hook(self.write(text))
        self.assertEqual(completed.returncode, 1)
        self.assertIn("no Signed-off-by trailer", completed.stderr)
        self.assertIn("carries tool attribution", completed.stderr)

    def test_no_file_is_a_usage_error(self) -> None:
        completed = self.run_hook()
        self.assertEqual(completed.returncode, 2)
        self.assertIn("usage: check_commit_msg.py", completed.stderr)


if __name__ == "__main__":
    unittest.main()
