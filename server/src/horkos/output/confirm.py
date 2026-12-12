"""Typed confirmation, for the riskiest commands.

Source: design/guidelines/05-terminal-and-cli.md, "No-colour and plain fallbacks": the GO prompt
prints the tip SHA and asks the operator to type its 9 characters. There is deliberately no flag
that skips the prompt, and it refuses to run when standard input is not a terminal, so no script,
pipe or agent can answer it.
"""

import sys
from typing import TextIO

from horkos.output.console import Console
from horkos.output.exit_codes import ExitCode
from horkos.output.terminal import clean, is_tty, write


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
        )
    out.emit(clean(value))
    write(out.stdout, f"Type {out.accent(expected)} to {clean(action)}, or press Enter to cancel: ")
    try:
        answer = source.readline()
    except (OSError, ValueError):
        answer = ""
    if not answer:
        out.emit("")  # The input was closed: end the prompt's line.
    return answer.strip() == expected
