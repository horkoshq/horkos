#!/usr/bin/env python3
"""Write the list of engine contract rules, from the suite's own docstrings, for the docs site.

Each rule of the contract suite in server/src/horkos/engines/contract/ is one test method whose
docstring states the rule. docs/reference/engines.md includes the list this script writes, so
the page and the suite never drift: the file is listed in .horkos/generated.txt with this
command, and `horkos check generated` fails when a rule changes without it.

The source is read with `ast`, never imported, so the script needs neither pytest nor the
server's environment. Standard library only, so it runs the same on Linux, macOS and Windows:

    uv run --no-project python scripts/engine_rules.py
"""

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "server" / "src" / "horkos" / "engines" / "contract"
OUTPUT = ROOT / "docs" / "reference" / "engine-rules.md"
HEADER = (
    "<!-- Written by scripts/engine_rules.py from the rule docstrings in "
    "server/src/horkos/engines/contract/. Don't edit it: run the script again. -->"
)


@dataclass(frozen=True)
class Rule:
    name: str
    text: str
    scenarios: tuple[str, ...]


@dataclass(frozen=True)
class Group:
    title: str
    about: str
    rules: tuple[Rule, ...]


def _scenario_tuples(trees: list[ast.Module]) -> dict[str, tuple[str, ...]]:
    """Every module-level `NAME = (Scenario.X, ...)`, as NAME -> the scenarios' values."""
    found: dict[str, tuple[str, ...]] = {}
    for tree in trees:
        for node in tree.body:
            if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.Tuple)):
                continue
            elements = node.value.elts
            items = [each.attr.lower() for each in elements if isinstance(each, ast.Attribute)]
            for target in node.targets:
                if isinstance(target, ast.Name) and items:
                    found[target.id] = tuple(items)
    return found


def _parametrized(method: ast.FunctionDef, tuples: dict[str, tuple[str, ...]]) -> tuple[str, ...]:
    for decorator in method.decorator_list:
        if isinstance(decorator, ast.Call) and ast.unparse(decorator.func).endswith("parametrize"):
            values = decorator.args[1] if len(decorator.args) > 1 else None
            if isinstance(values, ast.Name):
                return tuples.get(values.id, ())
    return ()


def _docstring(node: ast.FunctionDef | ast.Module) -> str:
    """The node's docstring as one paragraph, or "" when it has none."""
    text = ast.get_docstring(node) or ""
    return " ".join(line.strip() for line in text.split("\n") if line.strip())


def read_groups(contract: Path = CONTRACT) -> list[Group]:
    """The rule groups, in the order EngineContract inherits them."""
    trees = {
        path.stem: ast.parse(path.read_text(encoding="utf-8")) for path in contract.glob("*.py")
    }
    tuples = _scenario_tuples(list(trees.values()))
    classes: dict[str, tuple[ast.ClassDef, ast.Module]] = {}
    for tree in trees.values():
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name.endswith("Rules"):
                classes[node.name] = (node, tree)
    contract_class = next(
        node
        for node in trees["__init__"].body
        if isinstance(node, ast.ClassDef) and node.name == "EngineContract"
    )
    groups: list[Group] = []
    for base in contract_class.bases:
        node, module = classes[ast.unparse(base)]
        methods = [
            each
            for each in node.body
            if isinstance(each, ast.FunctionDef) and each.name.startswith("test_")
        ]
        rules = tuple(
            Rule(each.name, _docstring(each), _parametrized(each, tuples)) for each in methods
        )
        title = node.name.removesuffix("Rules") + " rules"
        groups.append(Group(title, _docstring(module), rules))
    return groups


def render(groups: list[Group]) -> str:
    """The Markdown list: a heading and a sentence per group, then each rule."""
    count = sum(len(group.rules) for group in groups)
    lines = [HEADER, "", f"The suite has {count} rules, in {len(groups)} groups.", ""]
    for group in groups:
        lines += [f"### {group.title}", "", group.about, ""]
        for rule in group.rules:
            runs = f" Runs on each of: {', '.join(rule.scenarios)}." if rule.scenarios else ""
            lines.append(f"- `{rule.name}`: {rule.text}{runs}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    groups = read_groups(CONTRACT)
    missing = [rule.name for group in groups for rule in group.rules if not rule.text]
    if missing:
        print(f"error: these rules have no docstring: {', '.join(missing)}.", file=sys.stderr)
        fix = "fix: state each rule in its test method's docstring, then run this again."
        print(fix, file=sys.stderr)
        return 1
    OUTPUT.write_text(render(groups), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
