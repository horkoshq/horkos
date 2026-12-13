"""make_token(): the access token a starting server writes before it listens.

It goes in the state folder's access-token file, owner-only, so anything that finds the server
through server.json can read it by then: the lock comes first, then the ledger, then the token,
then the listeners. The file is removed after the listeners close (lifecycle._run).
"""

from pathlib import Path

from horkos.access import CantWriteToken, Sessions, new_access_token, write_token
from horkos.config import LoadedConfig
from horkos.logs import event
from horkos.output import ExitCode
from horkos.server.context import ServeError


def make_token(loaded: LoadedConfig, folder: Path) -> Sessions:
    """A new access token, written to the token file in `folder` before the server listens, so
    anything that finds the server through server.json can read it by then. Raises ServeError,
    exit 1, when it can't be written or isn't owner-only."""
    token = new_access_token()
    try:
        path = write_token(folder, token)
    except CantWriteToken as error:
        failed = ExitCode.FAILED
        raise ServeError(error.what, error.fix, code=error.code, exit_code=failed) from None
    event("auth.token_created", f"Wrote a new access token to {path}.", path=path)
    idle = loaded.config.server.session_idle_hours
    return Sessions(token, idle_hours=idle, folder=folder)
