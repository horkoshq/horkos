"""How `horkos secret set` takes a value: a hidden prompt, or one line of standard input.

The leak it prevents: a value typed where it shows. Never a command-line argument, which lands
in shell history and, on Linux, in /proc/<pid>/cmdline, readable by every user by default. The
prompt is getpass, asked twice: it reads from the terminal with echo off. When echo can't be
turned off, getpass would warn and read with echo on: Horkos turns that warning into a refusal,
before anything is typed, and asks for --stdin instead. --stdin reads one line from a pipe, for
scripts and password managers, and refuses a terminal, where the line would be echoed.

Sources, checked 13 Dec 2026: getpass, https://docs.python.org/3.13/library/getpass.html ("If
echo free input is unavailable getpass() falls back to printing a warning message to stream and
reading from sys.stdin and issuing a GetPassWarning"); /proc/<pid>/cmdline and hidepid,
https://man7.org/linux/man-pages/man5/proc.5.html.
"""

import getpass
import sys
import warnings
from collections.abc import Callable
from typing import TextIO

from horkos.output import ExitCode
from horkos.output.terminal import is_tty
from horkos.secrets.errors import BadSecretValue, SecretsError
from horkos.secrets.names import SecretName
from horkos.secrets.value import SecretValue

STDIN_FIX = (
    "pipe the value in with --stdin, such as: op read <ref> | horkos secret set <name> --stdin"
)


class Refused(SecretsError):  # noqa: N818 (named for what happened)
    """The value can't be taken safely this way. Exit code 4: refused by a gate."""

    code = "secrets.input-refused"
    exit_code = ExitCode.REFUSED


def read_value(
    name: SecretName,
    use_stdin: bool,
    *,
    stdin: TextIO | None = None,
    ask: Callable[[str], str] | None = None,
) -> SecretValue:
    """The value for `name`, from the hidden prompt or from one line of `stdin`."""
    source = stdin or sys.stdin
    ask = ask or getpass.getpass
    if use_stdin:
        if is_tty(source):
            what = "--stdin reads from a pipe, and here it's a terminal, which shows what you type."
            raise Refused(what, ["leave out --stdin to type it hidden."])
        line = source.readline()
        return SecretValue(line.removesuffix("\n").removesuffix("\r"))
    if not is_tty(source):
        raise Refused("The hidden prompt needs a terminal.", [STDIN_FIX])
    first = _hidden(ask, f"Value for {name} (hidden): ")
    second = _hidden(ask, f"Again, to confirm {name} (hidden): ")
    if first != second:
        fix = "run the command again, and paste the same value twice."
        raise BadSecretValue("The two values differ. Nothing was saved.", [fix])
    return first


def _hidden(ask: Callable[[str], str], prompt: str) -> SecretValue:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return SecretValue(ask(prompt))
        except getpass.GetPassWarning:
            raise Refused("This terminal can't hide what you type.", [STDIN_FIX]) from None
        except EOFError:
            raise BadSecretValue("The input closed before a value was typed.") from None
