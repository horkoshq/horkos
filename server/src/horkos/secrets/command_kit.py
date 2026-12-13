"""What every horkos secret command shares: its options, the name and scope it's given, the
keychain it uses, and how it ends on an error, with no value in any of them."""

from typing import Annotated, NoReturn

import typer

from horkos.output import Console, ExitCode, JsonValue, ToneName, failure_id, tone_item
from horkos.secrets.errors import SecretsError
from horkos.secrets.keychain import Keychain, pick
from horkos.secrets.listing import refusal_lines
from horkos.secrets.names import BadSecretName, Scope, SecretName, known

NameArgument = Annotated[str, typer.Argument(help="The secret's name, such as github-token.")]
ProjectFlag = Annotated[bool, typer.Option("--project", help="This project only.")]
UserFlag = Annotated[bool, typer.Option("--user", help="Every project of yours.")]
StdinFlag = Annotated[bool, typer.Option("--stdin", help="Read one line from standard input.")]
CustomFlag = Annotated[bool, typer.Option("--custom", help="A name Horkos doesn't know.")]
FOR = {"project": "for this project", "user": "for all your projects"}


def fail(out: Console, error: SecretsError, code: ExitCode = ExitCode.FAILED) -> NoReturn:
    """End the command with the error's what, fixes and code, and its id when the command is
    logged (log_command_error): as one JSON document with --json."""
    exit_code = getattr(error, "exit_code", code)
    error_id = failure_id(error.what, list(error.fixes), error.code)
    if out.json_mode:
        fixes: list[JsonValue] = list(error.fixes)
        out.json({"command": f"horkos {out.command}", "ok": False, "error": error.what,
                  "fix": fixes, "code": error.code, "error_id": error_id or None})  # fmt: skip
        raise typer.Exit(exit_code)
    reasons = getattr(error, "reasons", ())
    out.fail(error.what, list(error.fixes), exit_code, reasons, error_code=error.code,
             error_id=error_id)  # fmt: skip


def say(out: Console, tone: ToneName, text: str, err: bool = False) -> None:
    out.item(tone_item(tone, text), err=err)


def parse_name(out: Console, text: str, custom: bool) -> SecretName:
    try:
        name = SecretName.parse(text)
    except BadSecretName as error:
        fail(out, SecretsError(str(error), code="secrets.bad-name"), ExitCode.USAGE)
    if not custom and known(name) is None:
        what = f"{name} isn't a secret Horkos knows."
        fix = "run horkos secret list for the ones it knows, or pass --custom for a plugin's."
        fail(out, SecretsError(what, [fix], code="secrets.bad-name"), ExitCode.USAGE)
    return name


def scope_for(out: Console, name: SecretName, project: bool, user: bool) -> Scope:
    if project and user:
        fail(
            out,
            SecretsError("Pass --project or --user, not both.", code="secrets.bad-name"),
            ExitCode.USAGE,
        )
    entry = known(name)
    return "project" if project else "user" if user else entry.scope if entry else "user"


def keychain_for(out: Console) -> Keychain:
    try:
        chosen = pick()
    except SecretsError as error:
        fail(out, error)
    for line in refusal_lines(chosen.refused):
        say(out, ToneName.ATTENTION, line, err=True)
    return chosen
