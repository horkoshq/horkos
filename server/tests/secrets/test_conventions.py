"""Every process Horkos starts gets env=child_environment(...), so no child sees a secret.

An AST check over every module under server/src: each call that starts a process, through
subprocess, asyncio's create_subprocess_*, or os's exec, spawn, system and popen, must pass
env=child_environment(...). os.system and os.popen take no env, so they're refused outright, as
is any exec or spawn: there's no allowed exception today. A new one goes in ALLOWED, with why.
"""

import ast
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[2] / "src"
STARTERS = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output", "getoutput",
                   "getstatusoutput"},
    "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
}  # fmt: skip
OS_STARTERS = ("exec", "spawn", "posix_spawn", "system", "popen", "fork")
ALLOWED: dict[str, str] = {}
"""`<module path>:<line>` of a call allowed without child_environment, and why. Empty."""
SOURCES = sorted(SOURCE.rglob("*.py"))


def starts_a_process(call: ast.Call, imported: dict[str, str]) -> bool:
    """Whether `call` starts a process: subprocess.run(...), or run(...) after `from subprocess
    import run`, and the like."""
    function = call.func
    if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
        module = function.value.id
        if module == "os":
            return function.attr.startswith(OS_STARTERS)
        return function.attr in STARTERS.get(module, set())
    return bool(isinstance(function, ast.Name) and function.id in imported)


def scrubbed(call: ast.Call) -> bool:
    """Whether `call` passes env=child_environment(...)."""
    for keyword in call.keywords:
        if keyword.arg == "env" and isinstance(keyword.value, ast.Call):
            target = keyword.value.func
            return isinstance(target, ast.Name) and target.id == "child_environment"
    return False


def offenders(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = {
        alias.asname or alias.name: node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module in STARTERS
        for alias in node.names
        if alias.name in STARTERS[node.module]
    }
    relative = path.relative_to(SOURCE).as_posix()
    return [
        f"{relative}:{node.lineno}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and starts_a_process(node, imported)
        and not scrubbed(node)
        and f"{relative}:{node.lineno}" not in ALLOWED
    ]


@pytest.mark.parametrize("path", SOURCES, ids=lambda path: path.relative_to(SOURCE).as_posix())
def test_every_process_gets_the_scrubbed_environment(path: Path) -> None:
    assert offenders(path) == [], "start it with env=child_environment(...)"


def test_the_check_finds_each_way_to_start_a_process(tmp_path: Path) -> None:
    # Source text that is only parsed with ast below, never run.
    module = tmp_path / "bad.py"
    module.write_text(
        "import asyncio, os, subprocess\n"
        "from subprocess import check_output as co\n"
        "subprocess.run(['x'])\n"
        "subprocess.Popen(['x'], env={})\n"
        "asyncio.create_subprocess_exec('x')\n"
        "os.system('x')\n"
        "os.execvp('x', ['x'])\n"
        "co(['x'])\n"
        "subprocess.run(['x'], env=child_environment())\n",
        encoding="utf-8",
    )
    tree = ast.parse(module.read_text(encoding="utf-8"))
    imported = {"co": "subprocess"}
    flagged = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and starts_a_process(node, imported) and not scrubbed(node)
    ]
    assert sorted(flagged) == [3, 4, 5, 6, 7, 8]


def test_no_exception_is_allowed() -> None:
    assert ALLOWED == {}
