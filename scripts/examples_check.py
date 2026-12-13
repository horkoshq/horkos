#!/usr/bin/env python3
"""Check every example project in examples/ with the commands a new user runs on it.

For each example, `horkos config validate`, `horkos config models` and `horkos roles check`
must pass, and `horkos roles show` must render every agent. The examples are what a new user
copies first, so a change that breaks one fails `just check` and CI on Linux, macOS and Windows.

Each command is the real CLI in its own process, run in parallel in a bounded pool: the checks
are independent, and each one takes most of its time starting Python. The agents to render come
from `horkos roles check --json`, so the script reads no YAML itself. It runs in the server
project, so `python -m horkos` is the one under test:

    uv run --project server --locked python scripts/examples_check.py
"""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
TIMEOUT_SECONDS = 120
"""Far above the second or so each command takes, so only a hang reaches it."""
WORKERS = max(1, min(8, (os.cpu_count() or 2) - 1))
"""Leaves a core free, and caps the processes started at once."""


@dataclass(frozen=True)
class Result:
    command: tuple[str, ...]
    code: int
    output: str


def horkos(arguments: Sequence[str]) -> Result:
    """Run `python -m horkos` with `arguments` from the repository root, with no colour."""
    command = (sys.executable, "-m", "horkos", *arguments)
    environment = {**os.environ, "NO_COLOR": "1"}
    try:
        done = subprocess.run(  # noqa: S603 - the command is this script's own, never input.
            command,
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return Result(tuple(arguments), 1, f"timed out after {TIMEOUT_SECONDS} s")
    return Result(tuple(arguments), done.returncode, done.stdout + done.stderr)


def config_of(example: Path) -> str:
    return example.joinpath("horkos.yaml").relative_to(ROOT).as_posix()


def agents_of(result: Result) -> list[str]:
    """The agent ids in a passing `horkos roles check --json` run."""
    document = json.loads(result.output)
    return [agent for role in document["roles"] for agent in role["agents"]]


def main() -> int:
    examples = sorted(path.parent for path in EXAMPLES.glob("*/horkos.yaml"))
    if not examples:
        print("error: no example in examples/ has a horkos.yaml.", file=sys.stderr)
        return 1
    first: list[tuple[str, ...]] = []
    for example in examples:
        config = ("--config", config_of(example))
        first += [("config", "validate", *config), ("config", "models", *config)]
        first.append(("roles", "check", "--json", *config))
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(horkos, first))
        shows = [
            ("roles", "show", agent, "--config", result.command[-1])
            for result in results
            if result.command[:2] == ("roles", "check") and result.code == 0
            for agent in agents_of(result)
        ]
        results += list(pool.map(horkos, shows))
    failed = [result for result in results if result.code != 0]
    for result in results:
        mark = "ok  " if result.code == 0 else "FAIL"
        print(f"{mark} horkos {' '.join(result.command)}")
    for result in failed:
        print(f"\n--- horkos {' '.join(result.command)} exited {result.code}:\n{result.output}")
    if failed:
        print(f"error: {len(failed)} of {len(results)} checks failed.", file=sys.stderr)
        print("fix: correct each example above, then run just examples-check.", file=sys.stderr)
        return 1
    print(f"{len(results)} checks passed on {len(examples)} examples, {len(shows)} agents shown.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
