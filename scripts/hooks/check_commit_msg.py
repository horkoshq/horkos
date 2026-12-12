"""commit-msg hook. Checks the message git is about to commit:
  - It must have a Signed-off-by trailer, as "Sign your commits (DCO)" in CONTRIBUTING.md asks.
    The DCO check on pull requests also checks that the sign-off matches the commit author.
  - It must carry no tool attribution, as "AI-assisted contributions" in CONTRIBUTING.md asks.
Merge and revert messages that git writes itself need no sign-off.

    uv run --no-project python scripts/hooks/check_commit_msg.py <file that holds the message>

Standard library only. git itself strips the comments and parses the trailers, as it does when
it records the message, so the hook reads the message the way git will.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

# Lines that count as tool attribution, matched against every line of the message, ignoring case.
ATTRIBUTION_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"^\s*co-authored-by\s*:.*noreply@anthropic\.com",
        r"^\s*co-authored-by\s*:.*cursoragent@cursor\.com",
        r"^\s*co-authored-by\s*:.*[+<]copilot@users\.noreply\.github\.com",
        r"^\s*co-authored-by\s*:.*\[bot\]@users\.noreply\.github\.com",
        # Any run of characters that are not letters or digits, such as an emoji, then the phrase.
        r"^[\W_]*generated with ",
    )
)

# The line `git commit -v` puts above the diff: everything from it to the end is dropped.
SCISSORS = re.compile(r"^\S+ -+ >8 -+$")
MERGE_SUBJECT = re.compile(
    r"^Merge (branch|branches|remote-tracking branch|tag|commit) ", re.IGNORECASE
)
REVERT_SUBJECT = re.compile(r'^Revert ".*"$', re.IGNORECASE)
REVERT_BODY = re.compile(r"^This reverts commit [0-9a-f]{7,}", re.MULTILINE)
SIGN_OFF = re.compile(r"^signed-off-by: .+", re.IGNORECASE)


class Git:
    """The result of one git command: its exit code and its output, decoded."""

    def __init__(self, returncode: int, stdout: str) -> None:
        self.returncode = returncode
        self.stdout = stdout


def git(args: list[str], stdin: str = "", cwd: Path | None = None) -> Git:
    # Bytes in and out, so no newline is translated on Windows. A fixed program with a list of
    # arguments, never a shell.
    completed = subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        input=stdin.encode("utf-8", errors="surrogateescape"),
        capture_output=True,
        check=False,
        cwd=cwd,
    )
    return Git(completed.returncode, completed.stdout.decode("utf-8", errors="surrogateescape"))


def clean_message(raw: str, cwd: Path | None = None) -> str:
    """The message as git records it: no scissors part, no comment lines, no blank edges."""
    kept: list[str] = []
    # An editor on Windows may save CRLF line endings; git reads them as LF.
    for line in raw.replace("\r\n", "\n").split("\n"):
        if SCISSORS.match(line):
            break
        kept.append(line)
    stripped = git(["stripspace", "--strip-comments"], "\n".join(kept), cwd).stdout
    return stripped.replace("\r\n", "\n").rstrip("\n")


def is_written_by_git(message: str, cwd: Path | None = None) -> bool:
    if git(["rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=cwd).returncode == 0:
        return True
    subject = message.split("\n", 1)[0]
    if MERGE_SUBJECT.match(subject):
        return True
    return bool(REVERT_SUBJECT.match(subject) and REVERT_BODY.search(message))


def problems(message: str, msg_file: str, cwd: Path | None = None) -> list[str]:
    """Each problem with `message`, as the lines to print. Empty when the message passes."""
    if not message:
        return []  # Git refuses an empty message itself.
    found: list[str] = []
    if not is_written_by_git(message, cwd):
        trailers = git(["interpret-trailers", "--parse"], message + "\n", cwd).stdout
        if not any(SIGN_OFF.match(line) for line in trailers.splitlines()):
            found += [
                "commit-msg: the message has no Signed-off-by trailer.",
                "  Every commit must be signed off under the Developer Certificate of Origin.",
                "  Commit again with `git commit -s`, which adds the trailer for you. To reuse "
                "the message",
                f"  you wrote, run `git commit -s -e -F {msg_file}`.",
                "  If you were amending a commit, run `git commit --amend -s`.",
                '  See "Sign your commits (DCO)" in CONTRIBUTING.md.',
            ]
    attribution = [
        line
        for line in message.split("\n")
        if any(pattern.search(line) for pattern in ATTRIBUTION_PATTERNS)
    ]
    if attribution:
        found.append("commit-msg: the message carries tool attribution. Remove these lines:")
        found += [f"  {line}" for line in attribution]
        found += [
            "  Commit messages name no tools and carry no co-author trailers for tools.",
            "  Commit again with the lines removed, or run `git commit --amend` to edit the "
            "last message.",
            '  See "AI-assisted contributions" in CONTRIBUTING.md.',
        ]
    return found


def main(args: list[str]) -> int:
    if len(args) != 1:
        print("usage: check_commit_msg.py <commit message file>", file=sys.stderr)
        return 2
    raw = Path(args[0]).read_bytes().decode("utf-8", errors="surrogateescape")
    found = problems(clean_message(raw), args[0])
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
