"""The pure part of the docs site tooling: rewriting repository links, and checking the built site.

Nothing here imports Zensical or Markdown, so the tests run it with the standard library only.

- `rewrite_links` maps the links in a Markdown file to where they lead on the site. Pages and
  root files such as CONTRIBUTING.md link to each other with repository paths, so the links work
  on GitHub. The docs site publishes those root files under other paths, through snippet
  includes, so each link is rewritten for the page that shows it: to the site page that publishes
  its target, to a file in docs/, or to the file on GitHub.
- `check_site` reads every HTML page of the built site and fails on any internal link, image or
  anchor that leads nowhere. It never touches the network: external links are checked weekly by
  the Docs workflow.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

# --- Rewriting repository links ------------------------------------------------------------------

# An inline link or image target, `](target)` or `](target "title")`, and a reference definition,
# `[label]: target`. Targets with spaces must be written as <...> in Markdown; none here are.
_INLINE = re.compile(r"(?P<head>\]\()(?P<target>[^)\s]+)(?P<tail>(?:\s+\"[^\"]*\")?\))")
_REFERENCE = re.compile(r"^(?P<head>\s{0,3}\[[^\]]+\]:\s+)(?P<target>\S+)(?P<tail>.*)$")
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_CODE_SPAN = re.compile(r"(`+).+?\1")
_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


@dataclass(frozen=True)
class LinkMap:
    """Where repository paths lead on the site.

    docs_dir: the docs folder, relative to the repository root, such as "docs".
    pages: a repository file published by a site page, to that page's path in docs_dir.
    blob_url: the GitHub URL that a repository path is appended to, ending in "/".
    tree_url: the same for folders.
    is_dir: whether a repository path is a folder.
    """

    docs_dir: str
    pages: Mapping[str, str]
    blob_url: str
    tree_url: str
    is_dir: Callable[[str], bool] | None = None

    def target(self, path: str) -> str:
        """The repository path `path` (normalised, no fragment) as a docs path or a URL."""
        if path in self.pages:
            return self.pages[path]
        prefix = self.docs_dir.rstrip("/") + "/"
        if path.startswith(prefix):
            return path[len(prefix) :]
        folder = self.is_dir is not None and self.is_dir(path)
        return (self.tree_url if folder else self.blob_url) + path


def plain_path(path: str) -> str:
    r"""A Windows path without its verbatim prefix: \\?\D:\x becomes D:\x, \\?\UNC\s\x \\s\x.

    Zensical's Rust core canonicalises the config file's path, so on Windows root_dir carries the
    prefix while the paths Snippets passes do not. Python keeps a prefix it is given when it
    resolves a path, so the two would never compare equal. Other paths come back unchanged.
    """
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[len("\\\\?\\UNC\\") :]
    return path.removeprefix("\\\\?\\")


def _rewrite_target(target: str, source: str, page: str, links: LinkMap) -> str:
    """One link target, written in repository file `source`, as shown on docs page `page`."""
    if not target or target.startswith(("#", "/", "<")) or _SCHEME.match(target):
        return target
    path, hash_mark, fragment = target.partition("#")
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source), unquote(path)))
    if resolved.startswith("../") or resolved == "..":
        return target  # Outside the repository: the build reports it as a broken link.
    mapped = links.target(resolved)
    if _SCHEME.match(mapped):
        return mapped + hash_mark + fragment
    relative = posixpath.relpath(mapped, posixpath.dirname(page) or ".")
    return relative + hash_mark + fragment


def rewrite_links(lines: Iterable[str], source: str, page: str, links: LinkMap) -> list[str]:
    """Rewrite the links in the lines of repository file `source`, shown on docs page `page`.

    `source` is a path from the repository root, such as "CONTRIBUTING.md"; `page` is a path in
    the docs folder, such as "community/contributing.md". Code blocks and code spans are left as
    they are.
    """

    def inline(match: re.Match[str]) -> str:
        target = _rewrite_target(match["target"], source, page, links)
        return match["head"] + target + match["tail"]

    def outside_code(line: str) -> str:
        parts: list[str] = []
        position = 0
        for span in _CODE_SPAN.finditer(line):
            parts.append(_INLINE.sub(inline, line[position : span.start()]))
            parts.append(span.group(0))
            position = span.end()
        parts.append(_INLINE.sub(inline, line[position:]))
        return "".join(parts)

    result: list[str] = []
    fence: str | None = None
    for line in lines:
        opening = _FENCE.match(line)
        if fence is not None:
            if opening and opening.group(1)[0] == fence[0] and len(opening.group(1)) >= len(fence):
                fence = None
            result.append(line)
            continue
        if opening:
            fence = opening.group(1)
            result.append(line)
            continue
        reference = _REFERENCE.match(line)
        if reference:
            target = _rewrite_target(reference["target"], source, page, links)
            result.append(reference["head"] + target + reference["tail"])
            continue
        result.append(outside_code(line))
    return result


# --- Checking the built site ---------------------------------------------------------------------


@dataclass(frozen=True)
class Problem:
    page: str
    link: str
    reason: str

    def __str__(self) -> str:
        return f"{self.page}: {self.link}: {self.reason}"


class _Page(HTMLParser):
    """The ids a page defines, and the internal URLs it points at."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name: value for name, value in attrs if value is not None}
        for name in ("id", "name") if tag == "a" else ("id",):
            if name in values:
                self.ids.add(values[name])
        rel = values.get("rel", "")
        # A canonical link names the published URL, which may not exist yet when building.
        if tag in ("a", "link") and "href" in values and "canonical" not in rel:
            self.urls.append(values["href"])
        if tag in ("img", "script", "source", "iframe") and "src" in values:
            self.urls.append(values["src"])
        if tag in ("img", "source") and "srcset" in values:
            self.urls += [part.split()[0] for part in values["srcset"].split(",") if part.split()]


def _resolve(site: Path, page: Path, url: str) -> tuple[Path, str] | None:
    """The file and fragment an internal URL on `page` leads to, or None for an external URL."""
    parts = urlsplit(url)
    if parts.scheme or parts.netloc or url.startswith(("//", "data:", "mailto:")):
        return None
    if not parts.path:
        return page, unquote(parts.fragment)
    base = site if parts.path.startswith("/") else page.parent
    target = (base / unquote(parts.path).lstrip("/")).resolve()
    if parts.path.endswith("/") or target.is_dir():
        target = target / "index.html"
    return target, unquote(parts.fragment)


def check_site(site: Path, skip: Iterable[str] = ()) -> list[Problem]:
    """Every broken internal link, image, script or anchor in the HTML pages under `site`.

    `skip` lists pages, as paths relative to `site`, whose links are not checked: the 404 page
    is served at any missing address, so its links are absolute and only work once published.
    """
    site = site.resolve()
    skipped = set(skip)
    pages: dict[Path, _Page] = {}
    for path in sorted(site.rglob("*.html")):
        parser = _Page()
        parser.feed(path.read_text(encoding="utf-8"))
        pages[path.resolve()] = parser
    problems: list[Problem] = []
    for path, parser in pages.items():
        name = path.relative_to(site).as_posix()
        if name in skipped:
            continue
        for url in parser.urls:
            resolved = _resolve(site, path, url)
            if resolved is None:
                continue
            target, fragment = resolved
            if not target.is_relative_to(site):
                problems.append(Problem(name, url, "leads outside the site"))
            elif not target.is_file():
                problems.append(Problem(name, url, "no such file"))
            elif fragment and target.suffix == ".html":
                ids = pages[target].ids if target in pages else set()
                if fragment not in ids:
                    problems.append(Problem(name, url, f"no anchor #{fragment}"))
    return problems


# --- Files published at a fixed address ------------------------------------------------------------

PUBLISHED = ("schema/horkos.schema.json",)
"""Files the site must serve at exactly these paths, relative to the site's root. Each address is
written into files outside this repository: every horkos.yaml names the schema's URL in its first
line, so the file must never move."""


def missing_published(site: Path, published: Iterable[str] = PUBLISHED) -> list[str]:
    """Each file in `published` that the built site under `site` doesn't hold."""
    return [path for path in published if not (site / path).is_file()]
