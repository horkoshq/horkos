"""horkos ledger path: the ledger file Horkos reads, to open it in other tools."""

from horkos.ledger.commands.location import ConfigOption, LedgerOption, ledger_path
from horkos.output import Console


def path_command(out: Console, ledger: LedgerOption = None, config: ConfigOption = None) -> None:
    path = ledger_path(out, ledger, config)
    if out.json_mode:
        out.json({"path": str(path), "exists": path.is_file()})
        return
    out.emit(out.accent(str(path)))
