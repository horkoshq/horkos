"""horkos ledger migrate: bring an older ledger up to the schema this Horkos uses.

It shows each step, asks, backs the ledger up and checks the backup, then runs each step in a
transaction of its own. --check only says whether the ledger needs it, for scripts. It holds the
state folder's lock from start to end, --check and the question included, so it never runs beside
the room server or another migrate: while one holds the folder, it stops with who does, exit 4.
"""

from pathlib import Path
from typing import Annotated

import typer

from horkos.ledger import (
    LedgerError,
    LedgerStore,
    MigrationError,
    SchemaMigration,
    layout,
    migrations,
)
from horkos.ledger.commands.location import (
    ConfigOption,
    LedgerOption,
    hold_state,
    ledger_location,
)
from horkos.ledger.connect import open_reader
from horkos.logs import event
from horkos.output import (
    Console,
    ExitCode,
    Item,
    JsonValue,
    ToneName,
    YesOption,
    ask,
    stop,
    tone_item,
)
from horkos.state.logged import logged

CheckOption = Annotated[
    bool,
    typer.Option(
        "--check",
        help="Only check: exit 1 when the ledger needs migrating and 0 when it doesn't. Writes "
        "nothing.",
    ),
]


def migrate_command(
    out: Console,
    ledger: LedgerOption = None,
    config: ConfigOption = None,
    check: CheckOption = False,
    yes: YesOption = False,
) -> None:
    where = ledger_location(out, ledger, config)
    if not where.ledger.is_file():
        out.fail(
            f"There's no ledger at {where.ledger}.",
            "check --ledger, or paths.state in horkos.yaml.",
            error_code="ledger.missing",
        )
    with hold_state(out, where, "ledger migrate"), logged(out, where):
        _run(out, where.ledger, check, yes)


def _run(out: Console, path: Path, check: bool, yes: bool) -> None:
    version = _version(out, path)
    current = layout.SCHEMA_VERSION
    steps = migrations.plan_schema(version)
    step_data: list[JsonValue] = [_step(each) for each in steps]
    result: dict[str, JsonValue] = {
        "ok": True,
        "ledger": str(path),
        "from": version,
        "to": current,
        "steps": step_data,
        "backup": None,
    }
    if version > current:
        error = layout.newer_error(path, version)
        stop(out, result, error.what, error.fix, ExitCode.CONFIG, error_code=error.code)
    if version == current:
        _end(out, result, f"The ledger is already version {current}.")
        return
    if not out.json_mode:
        out.emit(f"The ledger is version {version}; this Horkos uses version {current}.")
        out.heading("Steps")
        out.items([_step_item(each) for each in steps])
    if check:
        what = f"The ledger is version {version} and needs migrating to {current}."
        stop(
            out,
            result,
            what,
            "run horkos ledger migrate to update it.",
            error_code="ledger.older-version",
        )
    if not yes:
        declined = f"Nothing was changed: the ledger is still version {version}."
        ask(out, result, "Back up the ledger and migrate it?", declined)
    _migrate(out, path, result)


def _version(out: Console, path: Path) -> int:
    """The ledger's schema version, read without migrating or writing."""
    try:
        connection = open_reader(path)
        try:
            return layout.ledger_version(connection, path)
        finally:
            connection.close()
    except LedgerError as error:
        out.fail(
            error.what, error.fix or "check the path to the ledger file.", error_code=error.code
        )


def _migrate(out: Console, path: Path, result: dict[str, JsonValue]) -> None:
    try:
        with LedgerStore.open(path, migrate="auto") as store:
            done = store.migrated
    except MigrationError as error:
        backup = str(error.backup) if error.backup else None
        result |= {"backup": backup, "failed": error.step.file, "version": error.version}
        stop(out, result, error.what, error.fix, error_code=error.code)
    except LedgerError as error:
        stop(
            out,
            result,
            error.what,
            error.fix or "check the path to the ledger file.",
            error_code=error.code,
        )
    if done is not None:  # None only when a process that took no lock migrated it first.
        result["backup"] = str(done.backup)
        event("ledger.migrated", f"Migrated the ledger from version {done.from_version} to "
              f"{done.to_version}; the backup is {done.backup}.", from_version=done.from_version,
              to_version=done.to_version, backup=done.backup)  # fmt: skip
        if not out.json_mode:
            out.heading("Migrated")
            out.facts([("Backup", str(done.backup))])
    _end(out, result | {"applied": True}, f"The ledger is now version {layout.SCHEMA_VERSION}.")


def _step(step: SchemaMigration) -> JsonValue:
    return {
        "from": step.from_version,
        "to": step.version,
        "file": step.file,
        "description": step.description,
    }


def _step_item(step: SchemaMigration) -> Item:
    cells = f"version {step.from_version} to {step.version}"
    return tone_item(ToneName.INFO, cells, title=step.description)


def _end(out: Console, result: dict[str, JsonValue], summary: str) -> None:
    if out.json_mode:
        out.json({"applied": False} | result)
    else:
        out.summary(summary)
