"""LedgerError: what went wrong with a ledger, and what to do about it."""


class LedgerError(Exception):
    """A ledger can't be opened, or refused a write. `fix` says what to do, when known."""

    def __init__(self, what: str, fix: str = "") -> None:
        super().__init__(what)
        self.what = what
        self.fix = fix
