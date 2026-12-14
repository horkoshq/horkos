"""Remote URLs: the host and owner/name they point to, and the same URL without credentials.

git takes these forms (git-clone(1), GIT URLS, checked 14 Dec 2026 against git 2.56,
https://git-scm.com/docs/git-clone#_git_urls):
- ssh://[<user>@]<host>[:<port>]/<path>, git://, http[s]:// and ftp[s]://<host>[:<port>]/<path>;
- the scp-like [<user>@]<host>:<path>, recognised only when there is no slash before the first
  colon, so C:\\code or ./a:b is a local path;
- local paths and file:// URLs, which have no host;
- <transport>::<address>, which hands <address> to a remote helper.
GitHub and GitHub Enterprise serve a repository at <host>/<owner>/<name>, with or without .git.

A credential can sit in a URL: https://<token>@github.com/acme/shop or
https://dana:<password>@host/acme/shop. Nothing Horkos shows or logs holds one: strip it first.
"""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

_SCP_LIKE = re.compile(r"(?:(?P<user>[^@/:]+)@)?(?P<host>[^@/:]{2,}):(?P<path>.*)")
"""[user@]host:path, with no slash before the first colon. A one-letter host is a Windows drive."""

_HELPER = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*::")
_AUTHORITY = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*://)(?P<authority>[^/]*)")
"""A URL's scheme, then everything up to the first /, as git reads it: a password may hold @, #
or ?, so the user and password end at the last @ before that /, never where urlsplit stops."""
_USERINFO = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*://)[^/\s]*@")
"""The same, in any text: greedy, so it reaches the last @ before the host."""


@dataclass(frozen=True, slots=True)
class RemoteAddress:
    """Where a remote URL points: its host, in lowercase, and the last two parts of its path."""

    host: str
    owner: str
    name: str

    @property
    def slug(self) -> str:
        """owner/name, as GitHub writes a repository."""
        return f"{self.owner}/{self.name}"


def parse_remote_url(url: str) -> RemoteAddress | None:
    """The host and owner/name `url` points to, or None for a local path or a URL with less
    than two parts in its path."""
    url = url.strip()
    helper = _HELPER.match(url)
    if helper is not None:
        return parse_remote_url(url[helper.end() :])
    if "://" in url:
        try:
            parts = urlsplit(strip_credentials(url))
            host = parts.hostname
        except ValueError:
            return None
        return None if not host or parts.scheme == "file" else _address(host, parts.path)
    found = _SCP_LIKE.fullmatch(url)
    if found is None:
        return None
    return _address(found["host"], found["path"])


def _address(host: str, path: str) -> RemoteAddress | None:
    path = path.strip("/")
    if path.lower().endswith(".git"):
        path = path[:-4]
    parts = [part for part in path.split("/") if part]
    if len(parts) < 2:
        return None
    return RemoteAddress(host.lower(), parts[-2], parts[-1])


def strip_credentials(url: str) -> str:
    """`url` with no credentials: no user or password before the host of an http(s), ftp(s) or
    git URL, where a token can stand as the user, and no password in an ssh one, whose user is
    an account name such as git. Other text is kept as it is."""
    helper = _HELPER.match(url)
    if helper is not None:
        return url[: helper.end()] + strip_credentials(url[helper.end() :])
    found = _AUTHORITY.match(url)
    if found is None or "@" not in found["authority"]:
        return url
    userinfo, _, host = found["authority"].rpartition("@")
    kept = userinfo.split(":", 1)[0] + "@" if "ssh" in found["scheme"].lower() else ""
    return found["scheme"] + kept + host + url[found.end() :]


def scrub(text: str) -> str:
    """`text`, such as a message from git, with every user and password before a host taken out
    of any URL in it."""
    return _USERINFO.sub(r"\g<scheme>", text)
