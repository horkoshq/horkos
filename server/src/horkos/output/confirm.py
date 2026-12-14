"""Confirmation: a yes or no question, and typed confirmation for the riskiest commands.

Source: design/guidelines/05-terminal-and-cli.md, "No-colour and plain fallbacks": the GO prompt
prints the tip SHA and asks the operator to type its 9 characters. There is deliberately no flag
that skips the prompt, and it refuses to run when standard input is not a terminal, so no script,
pipe or agent can answer it. A yes or no question refuses the same way; a command that asks one
takes --yes, for scripts. ask_line asks for a line of text, such as a reason, the same way.
"""

import sys
from typing import TextIO

from horkos.output.console import Console
from horkos.output.exit_codes import ExitCode
from horkos.output.terminal import clean, is_tty, write


def confirm(out: Console, question: str, *, stdin: TextIO | None = None) -> bool:
    """Ask `question` and return whether the answer is y or yes, in any case. Anything else,
    Enter alone or closed input is no.

    `question` ends with its mark, such as `Apply these changes to horkos.yaml?`; ` [y/N] ` is
    added. When standard input is not a terminal, this prints an error and exits with 4,
    refused by a gate: the command's --yes answers for a script.
    """
    source = stdin or sys.stdin
    if not is_tty(source):
        out.fail(
            f"this needs an answer from a terminal: {clean(question)}",
            "pass --yes to answer yes without a terminal, or run the command again in an "
            "interactive terminal.",
            ExitCode.REFUSED,
            error_code="input.needs-terminal",
        )
    write(out.stdout, f"{clean(question)} [y/N] ")
    answer = _read(source)
    if not answer:
        out.emit("")  # The input was closed: end the prompt's line.
    return answer.strip().lower() in ("y", "yes")


def confirm_typed(
    out: Console,
    value: str,
    length: int,
    *,
    action: str,
    stdin: TextIO | None = None,
) -> bool:
    """Print `value`, then ask for its first `length` characters. Return whether they match.

    `action` completes the prompt: `Type a3f9c21e0 to give GO, or press Enter to cancel: `.
    Pressing Enter, typing anything else or closing the input returns False. When standard
    input is not a terminal, this prints an error and exits with 4, refused by a gate.
    """
    source = stdin or sys.stdin
    expected = clean(value)[:length]
    if length < 1 or len(expected) < length:
        raise ValueError(f"cannot ask for {length} characters of a {len(expected)}-character value")
    if not is_tty(source):
        out.fail(
            f"confirmation needs a terminal: type {expected} to {clean(action)}.",
            "run the command again in an interactive terminal. It can't be confirmed from a "
            "script or a pipe.",
            ExitCode.REFUSED,
            error_code="input.needs-terminal",
        )
    out.emit(clean(value))
    write(out.stdout, f"Type {out.accent(expected)} to {clean(action)}, or press Enter to cancel: ")
    answer = _read(source)
    if not answer:
        out.emit("")  # The input was closed: end the prompt's line.
    return answer.strip() == expected


def ask_line(out: Console, question: str, *, stdin: TextIO | None = None) -> str | None:
    """Ask `question` and return the line typed, trimmed: "" for Enter alone or closed input.
    None when standard input isn't a terminal, so the caller refuses with its own fix, such as
    the flag that gives the answer: no script or pipe answers a question meant for a person."""
    source = stdin or sys.stdin
    if not is_tty(source):
        return None
    write(out.stdout, f"{clean(question)} ")
    answer = _read(source)
    if not answer:
        out.emit("")  # The input was closed: end the prompt's line.
    return answer.strip()


def _read(source: TextIO) -> str:
    """One line of the answer, or "" when the input is closed or broken."""
    try:
        return source.readline()
    except (OSError, ValueError):
        return ""
