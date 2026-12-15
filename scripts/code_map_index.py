"""Write the code map's index page, the one page every reader opens first, as text.

In this order: the one-sentence model; how to use the map, in four steps; every top-level server
package with what it's for, its modules in reading order, what it depends on, what uses it and its
tests; the top-level modules; the web and desktop files; what the map doesn't tell you and where to
look; and how it's kept current, with the one rule it relies on.
"""

from __future__ import annotations

from code_map_read import Code
from code_map_write import cell, front, link, listed, row

MODEL = (
    "The code map is written from the code itself, so it's always right: it lists every package and"
    " module with what each one is for, what it offers and what it uses, in the order to read them,"
    " so you can find the code a change needs without searching for it."
)
USE = """## How to use it

People and coding agents use it the same way. Read one package page, not the whole map.

1. Read [How the code fits](../how-it-fits.md) once: the layers, and how a request, a ledger
   event and a command move through them.
2. Find the package in the table below.
3. Open its page and read its modules in the order listed.
4. Open the modules you need.
"""
ELSEWHERE = """## What the map doesn't tell you

- Why the code is shaped this way: the [architecture decisions](../../adr/index.md).
- What each config key does: the [configuration reference](../../reference/configuration.md).
- What's planned: the [roadmap](../../community/roadmap.md).
- The rules every change follows: [Contributing](../../community/contributing.md).

## Keeping it current

The map is generated: `just code-map` rewrites every page in this folder and removes any it didn't
write. It's listed in `.horkos/generated.txt`, so CI fails when the code's shape changes without it.

It relies on one rule: **every source file says what it is in its first lines.** A Python module
does it in its docstring, whose first sentence is its summary here; a web or desktop file in a
leading comment, whose first line is. The map refuses a file that doesn't, and names it.

A package sets its reading order by listing its modules in its `__init__.py` docstring, one per
line, each line starting with the file name, as `horkos.rooms` does. The rest follow alphabetically.
"""
ABOUT = (
    "Every package and module of Horkos, written from the code: what each is for, what it offers"
    " and uses, and the order to read them."
)
NAMES = (
    "In Depends on and Used by, a name without a page is a top-level module, and `horkos` is the"
    " package's own `__init__.py`."
)
HEADS = ("Package", "What it's for", "Modules", "Depends on", "Used by", "Tests")


def index_page(repo: str, code: Code, files: list[tuple[str, str]], tests: list[str]) -> str:
    """The map's first page."""
    lines = [*front("Code map", ABOUT), "# Code map", "", MODEL, "", USE, "## Server packages", ""]
    lines += [row(*HEADS), row(*["---"] * len(HEADS))]
    for p in code.packages[1:]:
        if "/" not in p.path:
            names = [m.path.rpartition("/")[2].removesuffix(".py") for m in p.modules[1:]]
            inner = [n.path for n in code.packages if n.path.startswith(f"{p.path}/")]
            names += [f"{path.partition('/')[2]}/" for path in inner]
            found = link(repo, p.tests) if p.tests else "none"
            cells = [f"[{p.path}]({p.path}.md)", cell(p.purpose), listed(tuple(names))]
            lines.append(row(*cells, listed(p.depends), listed(p.used_by), found))
    top = ", ".join(f"`{m.path}`" for m in code.packages[0].modules)
    lines += ["", NAMES, "", "## Top-level modules", ""]
    lines += [
        f"The modules outside any package, {top}, are on [Top-level modules](modules.md).",
        "",
    ]
    lines += ["## Web and desktop", "", row("File", "What it is"), row("---", "---")]
    lines += [row(link(repo, path), cell(text)) for path, text in files]
    tested = ", ".join(link(repo, path) for path in tests) or "none"
    return "\n".join([*lines, "", f"Their tests: {tested}.", "", ELSEWHERE])
