"""The access errors: each says what happened and the fix, and carries its catalogue code.

None ever holds a credential: a message names a path, a mode or a step, never a value, so it's
safe in a log, an error line or a --json document.
"""


class AccessError(Exception):
    """An access problem: `what` happened, `fix` it, and its `code` in horkos.errors."""

    code = "auth.cant-write-token"

    def __init__(self, what: str, fix: str, *, code: str | None = None) -> None:
        super().__init__(what)
        self.what, self.fix = what, fix
        if code is not None:
            self.code = code


class CantWriteToken(AccessError):  # noqa: N818 (named for what's wrong)
    """The server can't write its token file, or it isn't owner-only afterwards: it won't
    listen."""

    code = "auth.cant-write-token"


class TokenFileError(AccessError):
    """The CLI can't use the token file: missing, unreadable, open to others or malformed."""

    code = "client.token-missing"


class TokenMissing(TokenFileError):  # noqa: N818 (named for what's wrong)
    def __init__(self, path: object) -> None:
        super().__init__(
            f"There's no access token at {path}.",
            "start the server with horkos serve. If one is running, it may be older than this "
            "CLI: stop it and start it again.",
        )


class TokenUnreadable(TokenFileError):  # noqa: N818 (named for what's wrong)
    def __init__(self, path: object, reason: str) -> None:
        super().__init__(
            f"Can't read the access token at {path}: {reason}.",
            "check that you run the CLI as the user who started the server.",
        )


class TokenUnsafe(TokenFileError):  # noqa: N818 (named for what's wrong)
    """The file is open to other users, or owned by another: never used."""

    code = "client.token-unsafe"

    def __init__(self, path: object, reason: str) -> None:
        super().__init__(
            f"The access token at {path} isn't safe to use: {reason}.",
            f"stop the server, run chmod 600 {path} (or delete the file), check who else could "
            "have read it, then start the server again: it makes a new token.",
        )


class TokenMalformed(TokenFileError):  # noqa: N818 (named for what's wrong)
    def __init__(self, path: object) -> None:
        super().__init__(
            f"The file at {path} doesn't hold an access token.",
            "restart the server with horkos stop and horkos serve: it writes a new token.",
        )
