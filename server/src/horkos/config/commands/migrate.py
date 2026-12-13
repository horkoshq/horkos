"""horkos config migrate: update horkos.yaml to the format this Horkos reads.

It shows each step and the change as a diff, checks the result as load_config would, and
writes only when you confirm, atomically, after a backup. --check only says whether the file
needs it, for CI.
"""

from collections.abc import Sequence
from typing import Annotated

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
from horkos.config.commands.validate import show_problems, shown
from horkos.config.commands.writing import list_problems
from horkos.output import Console, Item, JsonValue, ToneName, YesOption, ask, stop, tone_item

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


def migrate_command(
    out: Console, config: ConfigOption = None, check: CheckOption = False, yes: YesOption = False
) -> None:
    try:
        found = read_version(config)
    except ConfigLoadError as error:
        show_problems(out, error)
    name = shown(found.file)
    result: dict[str, JsonValue] = {"ok": True, "file": name, "from": found.version, "backup": None}
    if found.version == found.current:
        result |= {"to": found.current, "steps": [], "diff": "", "valid": None}
        _end(out, result, f"{name} is already version {found.current}.")
        return
    document = ConfigDocument.load(found.file, shown_as=found.shown_as)
    try:
        steps = migrate(document, _registry)
    except EditError as error:
        result |= {"to": found.current, "steps": [], "diff": "", "valid": False}
        stop(
            out,
            result,
            f"a migration step failed: {error} Nothing was written.",
            _bug(),
            error_code="config.migration-failed",
        )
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
        stop(
            out,
            result,
            what,
            "run horkos config migrate to update it.",
            error_code="config.needs-migrating",
        )
    if not yes:
        declined = f"Nothing was written: {name} is still version {found.version}."
        ask(out, result, f"Apply these changes to {name}?", declined)
    try:
        backup = replace_file(found.file, text, backup_version=found.version)
    except WriteError as error:
        stop(out, result, error.message, error.fix, error_code=error.code)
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
        result["problems"] = list_problems(out, error.problems)
        stop(
            out,
            result | {"valid": False},
            f"the migrated {shown(found.file)} doesn't pass its checks, so nothing was written.",
            [
                "if a problem is in a part no step changed, correct it, then run horkos config "
                "migrate again.",
                f"otherwise {_bug()}",
            ],
            error_code="config.change-has-problems",
        )
    result["valid"] = True


def _bug() -> str:
    return f"it's a bug in Horkos: please report it at {REPORT_URL} with this output."


def _step(step: Migration) -> JsonValue:
    return {"from": step.from_version, "to": step.to_version, "description": step.description}


def _step_item(step: Migration) -> Item:
    cells = f"version {step.from_version} to {step.to_version}"
    return tone_item(ToneName.INFO, cells, title=step.description)


def _end(out: Console, result: dict[str, JsonValue], summary: str) -> None:
    if out.json_mode:
        out.json({"applied": False} | result)
    else:
        out.summary(summary)
