"""The sign-in link horkos open makes, and how it opens it.

The link is `<base>/sign-in#code=<code>`. The code is in the fragment, which "is not sent to the
server when the URI is requested", so it never reaches a log, a proxy or a Referer. The base is
the server's own http(s)://127.0.0.1:<port> by default; --url names another, such as your
proxy's https://room.example.org, and must be one of the server's own names on its port or a
name in server.allowed_hosts, checked before any code is made.

webbrowser.open() "Returns True if a browser was successfully launched, False otherwise". On
Linux and other Unix systems with no display, it falls back to a text-mode browser in this
terminal, which then "will block until the user exits the browser", so with neither DISPLAY nor
WAYLAND_DISPLAY set (over SSH, say), and no BROWSER chosen, the link is printed instead. macOS
and Windows always have their default browser. Sources, checked 13 Dec 2026:
https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Fragment and
https://docs.python.org/3.13/library/webbrowser.html
"""

import os
import sys
import webbrowser
from collections.abc import Callable, Mapping
from urllib.parse import urlsplit

from horkos.client import ClientError, Located
from horkos.server.middleware.host_check import OWN_NAMES, split_host

PAGE = "/sign-in"
GRAPHICAL = ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER")


def bad_url(given: str, why: str) -> ClientError:
    return ClientError(f"--url {given} {why}.",
                       "pass the address you open the room at: the server's own, such as "
                       "http://127.0.0.1:8787, or a name in server.allowed_hosts, such as "
                       "https://room.example.org.", code="client.bad-url")  # fmt: skip


def sign_in_base(located: Located, given: str | None, allowed_hosts: tuple[str, ...]) -> str:
    """The base of the sign-in link: `given` once checked, or the server's own address."""
    if given is None:
        if not located.web_bases:
            raise ClientError("The server listens on a Unix socket only, so a browser can't "
                              "reach it directly.", "pass --url with your proxy's address, such "
                              "as https://room.example.org.", code="client.bad-url")  # fmt: skip
        return located.web_bases[0]
    parts = urlsplit(given.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise bad_url(given, "isn't an http or https address")
    if parts.username or parts.password or parts.path not in ("", "/") or parts.query:
        raise bad_url(given, "must be a scheme and a host only, with no path or query")
    name, port = split_host(parts.netloc)
    ports = {split_host(urlsplit(each).netloc)[1] for each in located.web_bases}
    own = name in OWN_NAMES and port in ports
    allowed = any(
        name == each and want in (None, port) for each, want in map(split_host, allowed_hosts)
    )
    if not (own or allowed):
        raise bad_url(given, "isn't one of the server's names or in server.allowed_hosts")
    return f"{parts.scheme}://{parts.netloc}"


def open_browser(
    link: str,
    *,
    environ: Mapping[str, str] | None = None,
    platform: str = sys.platform,
    launch: Callable[[str], bool] = webbrowser.open_new_tab,
) -> bool:
    """Open `link` in a graphical browser: False when there's none to open."""
    env = os.environ if environ is None else environ
    if platform not in ("darwin", "win32") and not any(env.get(name) for name in GRAPHICAL):
        return False
    try:
        return launch(link)
    except webbrowser.Error:
        return False
