"""horkos.client: how a command talks to the room server, with the access token.

    connect(folder) ──► find_server: a live lock, or "No server runs for this project."
                    ──► the exact address server.json records, never a name it resolves
                    ──► read_token: the token file, refused unless it's yours alone
                    ──► RoomClient: Authorization: Bearer on every request, short timeouts

The token is read and sent only after the lock and the address check out, so it never goes to an
address the lock doesn't vouch for. Every failure is a ClientError, or a TokenFileError from
horkos.access, with what happened, the fix and its catalogue code. horkos open and horkos token
use it now; horkos status, go and the rest will. Import from this package.
"""

import ssl
from pathlib import Path

from horkos.access import read_token
from horkos.client.http import Reply, RoomClient
from horkos.client.locate import Address, ClientError, Located, find_server


def connect(folder: Path, tls_cert: Path | None = None) -> RoomClient:
    """A client of the live server on `folder`. Over TLS, `tls_cert`, the server's own
    certificate, is the one it trusts. Raises ClientError or TokenFileError."""
    located = find_server(folder)
    token = read_token(folder)
    tls = None
    if tls_cert is not None and located.address.url.startswith("https://"):
        tls = ssl.create_default_context(cafile=str(tls_cert))
        tls.check_hostname = False  # The one certificate trusted is the server's own.
    return RoomClient(located, token, tls)


__all__ = ["Address", "ClientError", "Located", "Reply", "RoomClient", "connect", "find_server"]
