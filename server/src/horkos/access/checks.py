"""What a request carries: a credential from the Authorization header only, never from the URL.

Every credential goes in one place, `Authorization: Bearer <value>` (RFC 6750, section 2.1). A
request with a credential in its address is refused with 400: section 5.3 says "Bearer tokens
SHOULD NOT be passed in page URLs", since an address ends up in logs, browser history and
Referer headers. So the `access_token` query parameter of section 2.3 is refused, and so is any
text in the path or query shaped like a Horkos credential. A header with another scheme, such as
Basic, carries no Bearer credential: it's treated as none, and the refusal says so without an
error code, as section 3.1 asks: "If the request lacks any authentication information (e.g., the
client was unaware that authentication is necessary or attempted using an unsupported
authentication method), the resource server SHOULD NOT include an error code".
Comparing a value with what the server keeps is horkos.access.sessions' job, in constant time.
Source, checked 13 Dec 2026: https://www.rfc-editor.org/rfc/rfc6750
"""

from collections.abc import Mapping
from urllib.parse import parse_qsl, unquote

from horkos.access.formats import carries_credential

QUERY_PARAMETER = "access_token"
"""RFC 6750's query parameter for a token, refused."""
REALM = 'Bearer realm="horkos"'
"""The WWW-Authenticate challenge when no credential was sent."""
INVALID = f'{REALM}, error="invalid_token"'
"""The challenge when one was sent but is wrong or expired (section 3.1)."""
IN_URL = f'{REALM}, error="invalid_request"'
"""The challenge for a credential in the address: a malformed request, so 400 (section 3.1)."""
TOKEN_ONLY = f'{REALM}, error="insufficient_scope"'
"""The challenge when a browser session asks for what only the access token may do: 403."""
MAX_LENGTH = 512
"""The longest credential read: far past any Horkos value, so a huge header is never hashed."""


def bearer(headers: Mapping[str, str]) -> str | None:
    """The Bearer credential in `headers`' Authorization, or None when there's none: no header,
    another scheme, an empty or overlong value."""
    scheme, _, value = headers.get("Authorization", "").strip().partition(" ")
    value = value.strip()
    if scheme.lower() != "bearer" or not value or len(value) > MAX_LENGTH:
        return None
    return value


def in_url(raw_path: str, raw_query: str) -> bool:
    """Whether an address carries a credential: the access_token parameter, or a Horkos value in
    its path or query, decoded or not. Takes them as sent, before any decoding."""
    keys = {key.strip().lower() for key, _ in parse_qsl(raw_query, keep_blank_values=True)}
    if QUERY_PARAMETER in keys:
        return True
    texts = (raw_path, raw_query)
    return any(carries_credential(text) or carries_credential(unquote(text)) for text in texts)
