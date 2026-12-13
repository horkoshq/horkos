"""horkos ledger check: every check of the ledger, read-only, and what each found.

It runs SQLite's integrity_check, then the ledger's own: its version, its tables, triggers,
indexes and views, and the rules its events keep. It opens the file read-only, so it's safe on
a damaged ledger and while the room server writes.
"""

from horkos.backup_names import newest_backup
from horkos.ledger import Finding, LedgerError, full_check
from horkos.ledger.commands.location import ConfigOption, LedgerOption, ledger_path
from horkos.output import Console, Item, ToneName, tone_item


def check_command(out: Console, ledger: LedgerOption = None, config: ConfigOption = None) -> None:
    path = ledger_path(out, ledger, config)
    if not path.is_file():
        out.fail(
            f"There's no ledger at {path}.",
            "check --ledger, or paths.state in horkos.yaml.",
            error_code="ledger.missing",
        )
    try:
        findings = full_check(path)
    except LedgerError as error:
        out.fail(
            error.what, error.fix or "check the path to the ledger file.", error_code=error.code
        )
    out.items([_item(finding) for finding in findings])
    count = len(findings)
    if not count:
        out.finish(ok=True, summary="The ledger passed every check.", extra={"ledger": str(path)})
        return
    backup = newest_backup(path)
    restore = f"the newest backup, {backup}" if backup else "a backup of it"
    out.finish(
        ok=False,
        summary=f"The ledger failed {count} check{'' if count == 1 else 's'}: {path}.",
        fix=[
            f"stop the room server and restore {restore},",
            "or save what's readable with horkos ledger export --output FILE.",
        ],
        extra={"ledger": str(path)},
    )


def _item(finding: Finding) -> Item:
    return tone_item(
        ToneName.DANGER, finding.where, title=finding.what, what=finding.what, where=finding.where
    )
