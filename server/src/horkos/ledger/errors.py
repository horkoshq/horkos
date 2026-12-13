"""LedgerError: what went wrong with a ledger, and what to do about it."""


class LedgerError(Exception):
    """A ledger can't be opened, or refused a write. `fix` says what to do, when known; `code`
    is its code in horkos.errors, given where it's raised."""

    code: str

    def __init__(self, what: str, fix: str = "", *, code: str | None = None) -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix
        if code is not None:
            self.code = code


class DamagedError(LedgerError):
    """The ledger file is damaged: SQLite can't read some of it."""

    code = "ledger.damaged"
