"""The static half of the docs site's privacy check: nothing on the site loads from a third party.

PRIVACY.md promises that the docs site loads nothing from other sites. This reads every HTML page
and stylesheet of the built site and fails on anything it would load from another host, by RULE
below. So `<a href>` and other navigation pass. Every address the browser fetches by itself fails
when it is absolute (`https://host/...` or protocol-relative `//host/...`) and its host isn't the
site's own: scripts, stylesheets, preloads, preconnects, icons, the manifest, images, media,
frames, embeds, SVG references and every CSS `url()` and `@import`. Relative paths and `data:`
and `blob:` URIs never leave the site. The rel and attribute lists follow the HTML standard's
fetching elements (https://html.spec.whatwg.org/multipage/links.html#linkTypes).

Scripts can still request other hosts at run time. `scripts/docs_site_browser.py` catches those
by opening every page in Chromium. Standard library only, so the tests run without the docs group.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

RULE = "A page may link anywhere, but everything it loads must come from the site itself."

# Link types that make the browser fetch the target, or connect to its host.
LOADING_RELS = frozenset(
    {
        "stylesheet",
        "preload",
        "modulepreload",
        "prefetch",
        "prerender",
        "preconnect",
        "dns-prefetch",
        "icon",
        "shortcut",
        "apple-touch-icon",
        "apple-touch-icon-precomposed",
        "mask-icon",
        "manifest",
    }
)

# Attributes that load what they name, by element. `link` is handled through its rel above.
LOADING_ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "script": ("src",),
    "img": ("src", "srcset"),
    "source": ("src", "srcset"),
    "video": ("src", "poster"),
    "audio": ("src",),
    "track": ("src",),
    "iframe": ("src",),
    "frame": ("src",),
    "embed": ("src",),
    "object": ("data",),
    "input": ("src",),
    "image": ("href", "xlink:href"),
    "use": ("href", "xlink:href"),
    "feimage": ("href", "xlink:href"),
}

_CSS_URL = re.compile(r"""url\(\s*(?P<quote>['"]?)(?P<url>.*?)(?P=quote)\s*\)""", re.IGNORECASE)
_CSS_IMPORT = re.compile(r"""@import\s+(?P<quote>['"])(?P<url>.*?)(?P=quote)""", re.IGNORECASE)
# Schemes that fetch over the network. Any other (data:, blob:, about:, mailto:) never does.
_NETWORK_SCHEMES = frozenset({"http", "https", "ws", "wss", "ftp"})


@dataclass(frozen=True)
class Request:
    """Something a page or stylesheet loads from another host."""

    path: str
    line: int
    source: str
    url: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.source} loads {self.url}"


def outside_host(url: str, own_hosts: Iterable[str]) -> str | None:
    """The host `url` would be fetched from, when it is absolute and not one of `own_hosts`."""
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    parts = urlsplit(url)
    if parts.scheme.lower() not in _NETWORK_SCHEMES or not parts.hostname:
        return None
    host = parts.hostname.lower()
    return None if host in {own.lower() for own in own_hosts} else host


def css_urls(text: str) -> Iterator[tuple[int, str]]:
    """Each (line, address) a stylesheet loads, through url() or @import."""
    for pattern in (_CSS_URL, _CSS_IMPORT):
        for found in pattern.finditer(text):
            yield text.count("\n", 0, found.start()) + 1, found["url"]


def _srcset(value: str) -> list[str]:
    return [candidate.split()[0] for candidate in value.split(",") if candidate.strip()]


class _LoadedAddresses(HTMLParser):
    """Collects (line, what, address) for everything an HTML page loads."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[int, str, str]] = []
        self._in_style = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line = self.getpos()[0]
        values = {name.lower(): value or "" for name, value in attrs}
        names: tuple[str, ...] = LOADING_ATTRIBUTES.get(tag, ())
        if tag == "link" and LOADING_RELS & set(values.get("rel", "").lower().split()):
            names = ("href", "imagesrcset")
        for name in names:
            if name not in values:
                continue
            urls = _srcset(values[name]) if name.endswith("srcset") else [values[name]]
            self.found.extend((line, f"<{tag} {name}>", url) for url in urls)
        if "style" in values:
            self.found.extend(
                (line + offset - 1, f"<{tag} style>", url)
                for offset, url in css_urls(values["style"])
            )
        self._in_style = tag == "style"

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._in_style = False

    def handle_data(self, data: str) -> None:
        if self._in_style:
            line = self.getpos()[0]
            self.found.extend((line + offset - 1, "<style>", url) for offset, url in css_urls(data))


def page_requests(path: str, html: str, own_hosts: Iterable[str]) -> list[Request]:
    parser = _LoadedAddresses()
    parser.feed(html)
    parser.close()
    hosts = tuple(own_hosts)
    return [
        Request(path=path, line=line, source=source, url=url)
        for line, source, url in parser.found
        if outside_host(url, hosts)
    ]


def stylesheet_requests(path: str, css: str, own_hosts: Iterable[str]) -> list[Request]:
    hosts = tuple(own_hosts)
    return [
        Request(path=path, line=line, source="url()", url=url)
        for line, url in css_urls(css)
        if outside_host(url, hosts)
    ]


def scan_site(site: Path, own_hosts: Iterable[str]) -> tuple[list[Request], int]:
    """Everything the built site in `site` loads from another host, and how many files it read."""
    hosts = tuple(own_hosts)
    requests: list[Request] = []
    files = 0
    for path in sorted(site.rglob("*")):
        suffix = path.suffix.lower()
        if suffix not in {".html", ".css"}:
            continue
        files += 1
        relative = path.relative_to(site).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        scan = page_requests if suffix == ".html" else stylesheet_requests
        requests.extend(scan(relative, text, hosts))
    return requests, files
