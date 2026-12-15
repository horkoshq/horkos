"""Read the server's Python code into the model that scripts/code_map.py writes as the code map.

Modules under server/src/horkos/ are parsed with `ast`, never imported. (Checked 2026-12-14
against docs.python.org/3/library/ast.html: `get_docstring` gives None when there is none;
`ImportFrom.module` is None in `from . import x`, and `level` counts the dots, 0 when absolute.)
- Summary: the first sentence of the docstring's first paragraph, whitespace collapsed. A sentence
  ends at `. ` or at the paragraph's end; over 200 characters, it's cut at a word with `…`.
- Names: `__all__` when it's a list or tuple of strings, else the top-level classes and functions
  not starting with `_`, in source order.
- Uses: every `horkos.<x>` it imports, inside functions too, as its top-level package or module
  (`horkos.rooms.model` is `rooms`, `from horkos import __version__` is `horkos`), itself left out.
  Relative imports are skipped: the repo bans them, and they name no package.
A package is a folder with an `__init__.py`. Its purpose is that file's summary, less a leading
`horkos.<package>: `. Its modules read `__init__.py` first, then those its docstring lists (a line
whose first word is `<name>.py`, a module in that folder), then the rest alphabetically. It depends
on its modules' uses; used by is the reverse, and for a nested package counts the imports naming it.
A module with no docstring, or an empty one, is refused by its path, with the fix.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

LIMIT = 200
SOURCE = "server/src/horkos"
DOC_FIX = "no docstring. Fix: open it with a docstring whose first sentence says what it is."
_LISTED = re.compile(r"[A-Za-z_]\w*\.py")


class CodeMapError(Exception):
    """The files that don't say what they are, each with its fix."""


@dataclass(frozen=True)
class Module:
    path: str
    summary: str
    names: tuple[str, ...]
    uses: tuple[str, ...]
    targets: frozenset[str]


@dataclass(frozen=True)
class Package:
    path: str
    purpose: str
    modules: tuple[Module, ...]
    depends: tuple[str, ...]
    used_by: tuple[str, ...]
    tests: str | None


@dataclass(frozen=True)
class Code:
    packages: tuple[Package, ...]
    used_by: dict[str, tuple[str, ...]]


def shorten(text: str) -> str:
    """The text whole up to LIMIT characters, else cut at the last word boundary, with `…`."""
    if len(text) <= LIMIT:
        return text
    cut = text.rfind(" ", 0, LIMIT)
    return (text[:cut] if cut > 0 else text[: LIMIT - 1]) + "…"


def summary(doc: str) -> str:
    """The first sentence of the first paragraph, with whitespace collapsed."""
    flat = " ".join(re.split(r"\n\s*\n", doc.strip(), maxsplit=1)[0].split())
    end = flat.find(". ")
    return shorten(flat if end < 0 else flat[: end + 1])


def unit(path: str) -> str:
    """The top-level package or module a module path belongs to; `horkos` for the root."""
    return "horkos" if path == "__init__.py" else path.split("/")[0].removesuffix(".py")


def _names(tree: ast.Module) -> tuple[str, ...]:
    for one in (each for each in tree.body if isinstance(each, ast.Assign)):
        if ast.unparse(one.targets[0]) == "__all__" and isinstance(one.value, ast.List | ast.Tuple):
            values = (each.value for each in one.value.elts if isinstance(each, ast.Constant))
            return tuple(value for value in values if isinstance(value, str))
    kinds = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    return tuple(n.name for n in tree.body if isinstance(n, kinds) and not n.name.startswith("_"))


def _module(path: str, tree: ast.Module, doc: str, units: set[str]) -> Module:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    targets = frozenset(t for t in found if t.split(".")[0] == "horkos")
    named = {t.partition(".")[2].partition(".")[0] for t in targets}
    uses = {name if name in units else "horkos" for name in named} - {unit(path)}
    return Module(path, summary(doc), _names(tree), tuple(sorted(uses)), targets)


def _order(folder: str, doc: str, modules: dict[str, Module]) -> tuple[Module, ...]:
    words = [line.split()[0] for line in doc.splitlines() if line.split()]
    names = sorted(p.rpartition("/")[2] for p in modules if p.rpartition("/")[0] == folder)
    listed = [w for w in words if _LISTED.fullmatch(w) and w in names]
    order = dict.fromkeys(["__init__.py", *listed, *names])
    return tuple(modules[f"{folder}/{name}".lstrip("/")] for name in order)


def _package(root: Path, folder: str, doc: str, modules: dict[str, Module]) -> Package:
    order = _order(folder, doc, modules)
    top = folder.split("/")[0] or "horkos"
    inside = [m for path, m in modules.items() if path.startswith(f"{folder}/")] or order
    depends = tuple(sorted({name for m in inside for name in m.uses} - {top}))
    prefix = re.escape(f"horkos.{folder.replace('/', '.')}")
    named = re.compile(rf"{prefix}(\.|$)")
    hits = (m for m in modules.values() if any(named.match(t) for t in m.targets))
    users = tuple(sorted({unit(m.path) for m in hits} - {top}))
    purpose = re.sub(rf"^{prefix}: ", "", order[0].summary)
    if purpose != order[0].summary:
        purpose = purpose[:1].upper() + purpose[1:]
    tests = f"server/tests/{folder}/"
    found = folder and (root / tests).is_dir()
    return Package(folder, purpose, order, depends, users, tests if found else None)


def read_code(root: Path, problems: list[str]) -> Code:
    """Every package and module under SOURCE. Refuses `problems` and modules with no docstring."""
    trees: dict[str, ast.Module] = {}
    for file in (root / SOURCE).rglob("*.py"):
        if (file.parent / "__init__.py").is_file():
            trees[file.relative_to(root / SOURCE).as_posix()] = ast.parse(file.read_bytes())
    docs = {path: ast.get_docstring(tree) or "" for path, tree in sorted(trees.items())}
    missing = [f"{SOURCE}/{path}: {DOC_FIX}" for path, doc in docs.items() if not doc]
    if missing or problems:
        raise CodeMapError([*missing, *problems])
    units = {unit(path) for path in docs}
    modules = {path: _module(path, trees[path], doc, units) for path, doc in docs.items()}
    users: dict[str, set[str]] = {name: set() for name in sorted(units)}
    for module in modules.values():
        for name in module.uses:
            users[name].add(unit(module.path))
    folders = sorted({path.rpartition("/")[0] for path in modules})
    inits = {f: docs[f"{f}/__init__.py".lstrip("/")] for f in folders}
    packages = tuple(_package(root, f, inits[f], modules) for f in folders)
    return Code(packages, {name: tuple(sorted(found)) for name, found in users.items()})
