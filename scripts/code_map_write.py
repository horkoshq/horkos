"""Write the code map's package pages, its top-level modules page and its .nav.yml, as text.

Every function returns text and writes nothing, so the same model always gives the same bytes.
A page holds nothing that changes with every edit (no line or file counts, dates, hashes or
absolute paths), so it changes only when the shape of the code does. Module paths link to the file
on GitHub's main, under the repo_url that mkdocs.yml gives the docs site for its edit links.

A package page holds the package's own modules in reading order, then a `##` section for each
nested package, in the same shape. .nav.yml lists every page by name and title rather than with a
glob, so the order is this script's: the index, each package alphabetically, then the top-level
modules. The site reads it as a folder entry's own nav, as it reads docs/adr/.nav.yml (Zensical's
built-in support for awesome-nav's .nav.yml, zensical.org, checked 2026-12-14).
"""

from __future__ import annotations

import json

from code_map_read import SOURCE, Code, Module, Package, unit

HEADER = "<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->"
SHOWN = 8


def cell(text: str) -> str:
    """Text safe in a Markdown table cell and outside code."""
    return text.replace("|", "\\|").replace("*", "\\*").replace("<", "&lt;")


def row(*cells: str) -> str:
    return f"| {' | '.join(cells)} |"


def listed(names: tuple[str, ...]) -> str:
    return ", ".join(names) or "none"


def offers(names: tuple[str, ...]) -> str:
    """The first SHOWN names, then how many more."""
    shown = ", ".join(f"`{name}`" for name in names[:SHOWN]) or "nothing"
    return shown + (f" and {len(names) - SHOWN} more" if len(names) > SHOWN else "")


def link(repo: str, path: str, text: str = "") -> str:
    """A link to a file, or to a folder when `path` ends in `/`, on GitHub's main."""
    kind = "tree" if path.endswith("/") else "blob"
    return f"[`{text or path}`]({repo}/{kind}/main/{path})"


def front(title: str, description: str) -> list[str]:
    """The front matter the docs build requires, then the comment that says not to edit."""
    quoted = json.dumps(description, ensure_ascii=False)
    return ["---", f"title: {json.dumps(title)}", f"description: {quoted}", "---", "", HEADER, ""]


def _table(repo: str, modules: tuple[Module, ...], code: Code | None = None) -> list[str]:
    heads = ["Module", "What it is", "Offers", "Uses", *(["Used by"] if code else [])]
    lines = [row(*heads), row(*["---"] * len(heads))]
    for m in modules:
        cells = [link(repo, f"{SOURCE}/{m.path}", m.path), cell(m.summary), offers(m.names)]
        cells += [listed(m.uses), *([listed(code.used_by[unit(m.path)])] if code else [])]
        lines.append(row(*cells))
    return [*lines, ""]


def _section(repo: str, package: Package, level: str) -> list[str]:
    tests = link(repo, package.tests) if package.tests else "none"
    return [
        *(f"{level} {package.path}", "", cell(package.purpose), ""),
        *(f"**Depends on:** {listed(package.depends)}.", ""),
        *(f"**Used by:** {listed(package.used_by)}.", "", f"**Tests:** {tests}", ""),
        *_table(repo, package.modules),
    ]


def package_page(repo: str, code: Code, name: str) -> str:
    """The page of one top-level package: its own modules, then each nested package's."""
    own = [p for p in code.packages if p.path == name or p.path.startswith(f"{name}/")]
    first = own[0].modules[0].summary
    about = first if first.startswith(f"horkos.{name}:") else f"horkos.{name}: {first}"
    end = "Its modules in reading order, what each offers and uses."
    lines = front(f"Code map: {name}", f"{about} {end}") + _section(repo, own[0], "#")
    for nested in own[1:]:
        lines += _section(repo, nested, "##")
    return "\n".join(lines)


def modules_page(repo: str, code: Code) -> str:
    """The page of the modules at the top of horkos, outside any package."""
    root = code.packages[0]
    about = "The modules at the top of horkos, outside any package: what each is, offers and uses."
    lines = front("Code map: top-level modules", about)
    lines += ["# Top-level modules", "", cell(root.purpose), ""]
    lines += ["`horkos` in Uses and Used by means its `__init__.py`.", ""]
    return "\n".join([*lines, *_table(repo, root.modules, code)])


def nav(code: Code) -> str:
    """The folder's .nav.yml: the index, each package page, then the top-level modules."""
    lines = [f"# {HEADER[5:-4]}", "nav:", "  - index.md"]
    lines += [f'  - "{p.path}": {p.path}.md' for p in code.packages[1:] if "/" not in p.path]
    return "\n".join([*lines, '  - "Top-level modules": modules.md', ""])
