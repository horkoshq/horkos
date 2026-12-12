"""horkos config migrate: update horkos.yaml to the format this Horkos reads.

It shows each step and the change as a diff, checks the result as load_config would, and
writes only when you confirm, atomically, after a backup. --check only says whether the file
needs it, for CI.
"""

from collections.abc import Sequence
from typing import Annotated, NoReturn

import typer

from horkos.config import (
    MIGRATIONS,
    ConfigDocument,
    ConfigLoadError,
    EditError,
    FileVersion,
    Migration,
    WriteError,
    load_config,
    migrate,
    preview,
    read_version,
    replace_file,
)
from horkos.config.commands.options import ConfigOption
from horkos.config.commands.validate import problem_data, problem_item, show_problems, shown
from horkos.output import Console, ExitCode, Item, JsonValue, ToneName, confirm, tone_item

REPORT_URL = "https://github.com/horkoshq/horkos/issues/new/choose"

_registry: Sequence[Migration] = MIGRATIONS
"""The migrations the command runs. Its tests put a registry of fake versions here."""

CheckOption = Annotated[
    bool,
    typer.Option(
        "--check",
        help="Only check: exit 1 when horkos.yaml needs migrating and 0 when it doesn't. "
        "Writes nothing.",
    ),
]
YesOption = Annotated[
    bool,
    typer.Option("--yes", help="Apply the changes without asking. Needed without a terminal."),
]


def migrate_command(
    out: Console, config: ConfigOption = None, check: CheckOption = False, yes: YesOption = False
) -> None:
    try:
        found = read_version(config)
    except ConfigLoadError as error:
        show_problems(out, error)
    name = shown(found.file)
    result: dict[str, JsonValue] = {"ok": True, "file": name, "from": found.version}
    if found.version == found.current:
        result |= {"to": found.current, "steps": [], "diff": "", "valid": None}
        _end(out, result, f"{name} is already version {found.current}.")
        return
    document = ConfigDocument.load(found.file, shown_as=found.shown_as)
    try:
        steps = migrate(document, _registry)
    except EditError as error:
        result |= {"to": found.current, "steps": [], "diff": "", "valid": False}
        _stop(out, result, f"a migration step failed: {error} Nothing was written.", _bug())
    text = document.text()
    diff = preview(document.original, text, name)
    result |= {"to": found.current, "steps": [_step(each) for each in steps], "diff": diff}
    if not out.json_mode:
        out.emit(f"{name} is version {found.version}; this Horkos reads version {found.current}.")
        out.heading("Steps")
        out.items([_step_item(each) for each in steps])
        out.heading("Changes")
        out.diff(diff)
    _check_result(out, found, text, result)
    if check:
        what = f"{name} is version {found.version} and needs migrating to {found.current}."
        _stop(out, result, what, "run horkos config migrate to update it.")
    if not yes:
        _ask(out, result, name, found)
    try:
        backup = replace_file(found.file, text, version=found.version)
    except WriteError as error:
        _stop(out, result, error.message, error.fix)
    result |= {"applied": True, "backup": shown(backup) if backup else None}
    if not out.json_mode and backup is not None:
        out.heading("Written")
        out.facts([("Backup", shown(backup))])
    _end(out, result, f"{name} is now version {found.current}.")


def _check_result(
    out: Console, found: FileVersion, text: str, result: dict[str, JsonValue]
) -> None:
    """Check the migrated text with load_config, in memory. Stop with its problems if it fails."""
    try:
        load_config(found.file, environ={}, text=text)
    except ConfigLoadError as error:
        result["problems"] = [problem_data(problem) for problem in error.problems]
        if not out.json_mode:
            out.heading("Problems")
            out.items([problem_item(problem, out.width()) for problem in error.problems])
        _stop(
            out,
            result | {"valid": False},
            f"the migrated {shown(found.file)} doesn't pass its checks, so nothing was written.",
            [
                "if a problem is in a part no step changed, correct it, then run horkos config "
                "migrate again.",
                f"otherwise {_bug()}",
            ],
        )
    result["valid"] = True


def _ask(out: Console, result: dict[str, JsonValue], name: str, found: FileVersion) -> None:
    """Ask before writing. With --json, there's no one to ask: --yes or --check must say."""
    if out.json_mode:
        what, fix = "--json can't ask before writing.", "pass --yes to apply the changes."
        _stop(out, result, what, fix, ExitCode.USAGE)
    if not confirm(out, f"Apply these changes to {name}?"):
        out.summary(f"Nothing was written: {name} is still version {found.version}.")
        raise typer.Exit(ExitCode.FAILED)


def _bug() -> str:
    return f"it's a bug in Horkos: please report it at {REPORT_URL} with this output."


def _step(step: Migration) -> JsonValue:
    return {"from": step.from_version, "to": step.to_version, "description": step.description}


def _step_item(step: Migration) -> Item:
    cells = f"version {step.from_version} to {step.to_version}"
    return tone_item(ToneName.INFO, cells, title=step.description)


def _stop(
    out: Console,
    result: dict[str, JsonValue],
    what: str,
    fix: str | list[str],
    code: ExitCode = ExitCode.FAILED,
) -> NoReturn:
    """End with nothing written: the error and its fix, also in the JSON document."""
    if out.json_mode:
        fixes: list[JsonValue] = [fix] if isinstance(fix, str) else list(fix)
        stopped = {"ok": False, "applied": False, "backup": None, "error": what, "fix": fixes}
        out.json(result | stopped)
        raise typer.Exit(code)
    out.fail(what, fix, code)


def _end(out: Console, result: dict[str, JsonValue], summary: str) -> None:
    if out.json_mode:
        out.json({"applied": False, "backup": None} | result)
    else:
        out.summary(summary)
