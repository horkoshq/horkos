"""What the commands that write horkos.yaml share: --yes, the question before writing, the
problems that stop a change, and stopping with nothing written, in words and with --json."""

from collections.abc import Sequence
from typing import Annotated, NoReturn

import typer

from horkos.config import ConfigProblem
from horkos.config.commands.validate import problem_data, problem_item
from horkos.output import Console, ExitCode, JsonValue, confirm

YesOption = Annotated[
    bool,
    typer.Option("--yes", help="Apply the changes without asking. Needed without a terminal."),
]


def list_problems(out: Console, problems: Sequence[ConfigProblem]) -> list[JsonValue]:
    """Print the problems that stop a change under a heading. Returns them as --json gives
    them."""
    if not out.json_mode:
        out.heading("Problems")
        out.items([problem_item(problem, out.width()) for problem in problems])
    return [problem_data(problem) for problem in problems]


def ask(out: Console, result: dict[str, JsonValue], question: str, declined: str) -> None:
    """Ask `question` before writing, and end with `declined` unless the answer is yes. With
    --json there's no one to ask, so --yes must answer."""
    if out.json_mode:
        what, fix = "--json can't ask before writing.", "pass --yes to apply the changes."
        stop(out, result, what, fix, ExitCode.USAGE)
    if not confirm(out, question):
        out.summary(declined)
        raise typer.Exit(ExitCode.FAILED)


def stop(
    out: Console,
    result: dict[str, JsonValue],
    what: str,
    fix: str | list[str],
    code: ExitCode = ExitCode.FAILED,
) -> NoReturn:
    """End with nothing written: the error and its fix, also in the JSON document."""
    if out.json_mode:
        fixes: list[JsonValue] = [fix] if isinstance(fix, str) else list(fix)
        out.json(result | {"ok": False, "applied": False, "error": what, "fix": fixes})
        raise typer.Exit(code)
    out.fail(what, fix, code)
