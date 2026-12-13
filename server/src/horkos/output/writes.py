"""What every command that writes shares: --yes, the question before writing, and stopping with
nothing written, in words and with --json. horkos config migrate, config set and unset, and
horkos ledger migrate use them."""

from collections.abc import Sequence
from typing import Annotated, NoReturn

import typer

from horkos.output.confirm import confirm
from horkos.output.console import Console, JsonValue
from horkos.output.exit_codes import ExitCode
from horkos.output.failures import failure_id

YesOption = Annotated[
    bool,
    typer.Option("--yes", help="Apply the changes without asking. Needed without a terminal."),
]


def ask(out: Console, result: dict[str, JsonValue], question: str, declined: str) -> None:
    """Ask `question` before writing, and end with `declined` unless the answer is yes. With
    --json there's no one to ask, so --yes must answer."""
    if out.json_mode:
        what, fix = "--json can't ask before writing.", "pass --yes to apply the changes."
        stop(out, result, what, fix, ExitCode.USAGE, error_code="input.needs-terminal")
    if not confirm(out, question):
        out.summary(declined)
        raise typer.Exit(ExitCode.FAILED)


def stop(
    out: Console,
    result: dict[str, JsonValue],
    what: str,
    fix: str | list[str],
    code: ExitCode = ExitCode.FAILED,
    detail: Sequence[str] = (),
    *,
    error_code: str,
    error_id: str = "",
) -> NoReturn:
    """End with nothing written: the error, its detail lines, its fix, its catalogue code and
    its id when logged, or with --json, those in the JSON document, whose other fields carry the
    detail."""
    if out.json_mode:
        fixes: list[JsonValue] = [fix] if isinstance(fix, str) else list(fix)
        error_id = error_id or failure_id(what, fix, error_code)
        found = {"code": error_code, "error_id": error_id or None}
        out.json(result | {"ok": False, "applied": False, "error": what, "fix": fixes} | found)
        raise typer.Exit(code)
    out.fail(what, fix, code, detail, error_code=error_code, error_id=error_id)
