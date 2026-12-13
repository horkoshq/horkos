"""The `horkos check commit-title` command: check a commit or PR title against the commit rules.

The rules are in `.horkos/commits.toml`. The PR title workflow runs this with `--kind pr --stdin
--format github`, and the commit-msg hook with `--kind commit --message-file <file>`.

Exit codes, as for the other checks (see `horkos.checks.cli`): 0 when the title passes or is exempt;
1 when it breaks a rule, or when the environment stops the check (not in a git repository); 2 for a
usage error, such as no title or two, or a message file that can't be read; 3 when
`.horkos/commits.toml` is missing or malformed.
"""

import sys
from pathlib import Path
from typing import Annotated

import typer

from horkos.checks.annotations import OutputFormat, error_command
from horkos.checks.commit_rules import COMMIT_RULES, CommitRules, load_rules
from horkos.checks.commit_title import (
    DESCRIPTION_PLACEHOLDER,
    SCOPE_PLACEHOLDER,
    TYPE_PLACEHOLDER,
    TitleKind,
    Verdict,
    check_title,
    first_line,
    message_subject,
)
from horkos.checks.files import CheckError, UsageError, repo_root, run_git, without_bom
from horkos.checks.security_cli import refuse_json_with_github
from horkos.output import Console, ToneName, tone_item

COMMIT_TITLE_HELP = (
    f"Fail if a pull request title or commit header breaks the commit rules in "
    f"{COMMIT_RULES.as_posix()}: Conventional Commits with the allowed types and scopes, a length "
    f"limit, a lowercase first letter and no full stop. Give the title as an argument, on "
    f"standard input with --stdin, or as a commit message file with --message-file."
)
ANNOTATION_TITLES = {TitleKind.PR: "PR title", TitleKind.COMMIT: "Commit title"}
PLACEHOLDERS = (TYPE_PLACEHOLDER, SCOPE_PLACEHOLDER, DESCRIPTION_PLACEHOLDER)
RULES_HINT = f'see "Commits" in CONTRIBUTING.md; the rules are in {COMMIT_RULES.as_posix()}.'


# The characters PowerShell reads as a single quote: the ASCII one and the typographic ones.
_POWERSHELL_QUOTES = "'\u2018\u2019\u201a\u201b"


def shell_quoted(text: str, platform: str = sys.platform) -> str | None:
    """Quote `text` as one argument for the shell someone on `platform` most likely types in.

    Single quotes: in bash, zsh and sh everything inside them is literal, and in PowerShell
    everything but a single quote, so a title with neither kind of quote reads the same in all
    of them. On Windows the shell is PowerShell, which doubles a quote inside single quotes.
    Elsewhere it is POSIX: `'` becomes `'\\''`. Return None on Windows for a `"`, or a `\\` at
    the end: Windows PowerShell 5.1 wraps the argument in double quotes without escaping either,
    and PowerShell 7.3 escapes both, so no one spelling works in both.
    """
    if platform != "win32":
        return "'" + text.replace("'", "'\\''") + "'"
    if '"' in text or text.endswith("\\"):
        return None
    for quote in _POWERSHELL_QUOTES:
        text = text.replace(quote, quote * 2)
    return f"'{text}'"


def _rename_fix(title: str, pr: int | None) -> str:
    target = f" {pr}" if pr is not None else ""
    quoted = shell_quoted(title)
    if quoted is None:
        where = f"on its page or with gh pr edit{target}"
        return f"rename the pull request to the title above, {where}."
    return f"rename the pull request: gh pr edit{target} --title {quoted}"


def _fixes(
    verdict: Verdict, rules: CommitRules, kind: TitleKind, pr: int | None, from_file: bool
) -> list[str]:
    fixes = [f"use a title such as: {verdict.fixed}"]
    if any(placeholder in verdict.fixed for placeholder in PLACEHOLDERS):
        fixes.append("replace each <placeholder> with a value the rules allow.")
    if len(verdict.fixed) > rules.max_length:
        fixes.append(f"shorten the description to fit {rules.max_length} characters.")
    if kind is TitleKind.PR:
        fixes.append(_rename_fix(verdict.fixed, pr))
    elif from_file:
        fixes.append(
            "commit again with the header corrected; git keeps your message in .git/COMMIT_EDITMSG."
        )
    else:
        fixes.append("reword the commit: git commit --amend, or git rebase -i for an older one.")
    return [*fixes, RULES_HINT]


def _read_title(title: str | None, stdin: bool, message_file: Path | None, root: Path) -> str:
    given = [
        name
        for name, value in (
            ("a title", title is not None),
            ("--stdin", stdin),
            ("--message-file", message_file is not None),
        )
        if value
    ]
    if len(given) != 1:
        raise UsageError(
            "give exactly one of a title, --stdin and --message-file"
            + (f", not {' and '.join(given)}" if given else ""),
            'run, for example: horkos check commit-title "feat(web): add the queue board"',
        )
    if title is not None:
        return title
    if stdin or message_file is None:
        return first_line(without_bom(sys.stdin.buffer.read()).decode(errors="replace"))
    return message_subject(_read_message(message_file, root), _comment_char(root))


def _read_message(path: Path, root: Path) -> str:
    # pre-commit passes the path relative to the repository root, but uv runs the check in server/.
    candidates = [path] if path.is_absolute() else [path, root / path]
    for candidate in candidates:
        if candidate.is_file():
            try:
                return without_bom(candidate.read_bytes()).decode(errors="replace")
            except OSError as error:
                raise UsageError(
                    f"can't read the message file {path}: {error.strerror}",
                    "give a commit message file that exists, as git passes it to the hook.",
                ) from error
    raise UsageError(
        f"no message file at {path}",
        "give a commit message file that exists, as git passes it to the hook.",
    )


def _comment_char(root: Path) -> str:
    """The character git strips comment lines by: core.commentChar, or `#`."""
    try:
        value = run_git(root, "config", "--get", "core.commentChar").decode().strip()
    except CheckError:
        return "#"
    # With "auto", git picks a character the message doesn't use; `#` is its first choice.
    return value if value and value != "auto" else "#"


def _github(
    out: Console, verdict: Verdict, fixes: list[str], kind: TitleKind, summary: str
) -> None:
    for problem in verdict.problems:
        out.emit(error_command({"title": ANNOTATION_TITLES[kind]}, problem.message))
    # The title was cleaned of control characters, so no line here can start a workflow command.
    out.emit(summary)
    for fix in fixes:
        out.emit(f"Fix: {fix}")
    raise typer.Exit(1)


def commit_title_command(
    out: Console,
    title: Annotated[
        str | None,
        typer.Argument(help="The title to check, quoted.", show_default=False),
    ] = None,
    stdin: Annotated[
        bool,
        typer.Option("--stdin", help="Read the title from the first line of standard input."),
    ] = False,
    message_file: Annotated[
        Path | None,
        typer.Option(
            "--message-file",
            help="Check the header of this commit message file, after dropping comment lines and "
            "the scissors line as git does. A relative path is tried from here, then from the "
            "repository root.",
            show_default=False,
        ),
    ] = None,
    kind: Annotated[
        TitleKind,
        typer.Option(
            "--kind",
            help="pr: a pull request title, never exempt. commit: a local commit header, exempt "
            "when it matches exempt-commit-patterns, such as a merge or a fixup! commit.",
        ),
    ] = TitleKind.PR,
    pr: Annotated[
        int | None,
        typer.Option(
            "--pr",
            min=1,
            help="The pull request's number, for the gh pr edit fix.",
            show_default=False,
        ),
    ] = None,
    output_format: Annotated[
        OutputFormat,
        typer.Option(
            "--format",
            help="text: one line per problem. github: one GitHub Actions error annotation per "
            "problem, which shows on the workflow run.",
        ),
    ] = OutputFormat.TEXT,
) -> None:
    refuse_json_with_github(out, output_format)
    try:
        root = repo_root()
        raw = _read_title(title, stdin, message_file, root)
        rules = load_rules(root)
    except CheckError as error:
        out.fail(str(error), error.fix, error.exit_code, error_code=error.code)
    if message_file is not None and not raw:
        out.finish(ok=True, summary="The message is empty; git refuses an empty message itself.")
        return
    verdict = check_title(raw, rules, kind)
    noun = "PR title" if kind is TitleKind.PR else "commit header"
    extra = {
        "title": verdict.title,
        "kind": kind.value,
        "exempt": verdict.exempt,
        "length": len(verdict.title),
        "limit": rules.max_length,
    }
    if verdict.exempt:
        summary = f"Exempt from the commit rules (exempt-commit-patterns): {verdict.title}"
        out.finish(ok=True, summary=summary, extra=extra)
        return
    if verdict.ok:
        summary = f"The {noun} follows the commit rules: {verdict.title}"
        if output_format is OutputFormat.GITHUB:
            out.emit(summary)
            return
        out.finish(ok=True, summary=summary, extra=extra)
        return
    count = len(verdict.problems)
    summary = f"{count} {'problem' if count == 1 else 'problems'} in the {noun}: {verdict.title}"
    fixes = _fixes(verdict, rules, kind, pr, message_file is not None)
    if output_format is OutputFormat.GITHUB:
        _github(out, verdict, fixes, kind, summary)
    out.items(
        [
            tone_item(
                ToneName.DANGER,
                problem.rule,
                title=problem.message,
                rule=problem.rule,
                message=problem.message,
            )
            for problem in verdict.problems
        ]
    )
    out.finish(ok=False, summary=summary, fix=fixes, extra=extra | {"fixed": verdict.fixed})
