#!/usr/bin/env python3
"""Audit the server and web dependencies for known vulnerabilities, failing on any with a fix.

    uv run --no-project python scripts/deps_audit.py [--web-audit-level LEVEL]

1. `uv export` writes every package in server/uv.lock, every dependency group included, pinned
   and hashed, as a requirements file.
2. pip-audit checks that file, and `pnpm audit` checks web/pnpm-lock.yaml, each writing a JSON
   report. Both exit with 1 when they find an advisory, so their exit codes are ignored here.
3. `horkos check audit` reads both reports and decides what fails. It fails with 1 if a tool
   stopped without writing its report.

LEVEL is the lowest severity of web advisory pnpm reports: info, low, moderate, high or critical
(default low). The reports go to a temporary folder, deleted at the end. Standard library only,
with every tool run from PATH without a shell, so it runs the same on Linux, macOS and Windows.
`just deps-audit` runs it, and the Security workflow runs that recipe.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server"
WEB = ROOT / "web"
LEVELS = ("info", "low", "moderate", "high", "critical")

Runner = Callable[..., "subprocess.CompletedProcess[bytes]"]


def tool(name: str) -> str:
    """The full path of `name` on PATH. On Windows, `pnpm` is found as Corepack's pnpm.cmd."""
    found = shutil.which(name)
    if found is None:
        raise FileNotFoundError(f"{name} is not installed or not on PATH")
    return found


def steps(work: Path, level: str) -> list[tuple[list[str], Path | None, bool]]:
    """Each command, the file its standard output goes to, and whether it must succeed."""
    uv_run = [tool("uv"), "--directory", str(SERVER), "run", "--locked"]
    requirements = work / "requirements.txt"
    pip_report = work / "pip-audit.json"
    pnpm_report = work / "pnpm-audit.json"
    return [
        (
            [tool("uv"), "--directory", str(SERVER), "export", "--locked", "--all-groups",
             "--no-emit-project", "--quiet", "--format", "requirements-txt", "--output-file",
             str(requirements)],
            None,
            True,
        ),
        (
            [*uv_run, "pip-audit", "--disable-pip", "--requirement", str(requirements),
             "--progress-spinner", "off", "--format", "json", "--output", str(pip_report)],
            None,
            False,
        ),
        (
            [tool("pnpm"), "--dir", str(WEB), "audit", "--json", "--audit-level", level],
            pnpm_report,
            False,
        ),
        (
            [*uv_run, "horkos", "check", "audit", "--pip-audit", str(pip_report),
             "--pnpm-audit", str(pnpm_report)],
            None,
            True,
        ),
    ]


def audit(level: str, run: Runner = subprocess.run) -> int:
    with tempfile.TemporaryDirectory(prefix="horkos-deps-audit-") as work:
        for argv, output, must_pass in steps(Path(work), level):
            if output is None:
                code = run(argv, check=False).returncode
            else:
                with output.open("wb") as handle:
                    code = run(argv, stdout=handle, check=False).returncode
            if must_pass and code != 0:
                return code
    return 0


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="deps_audit.py", description=__doc__.splitlines()[0])
    parser.add_argument("--web-audit-level", choices=LEVELS, default="low")
    args = parser.parse_args(argv)
    try:
        return audit(args.web_audit_level)
    except FileNotFoundError as error:
        print(f"deps_audit.py: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
