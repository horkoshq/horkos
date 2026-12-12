"""What the hook scripts in this folder share: run a tool from PATH and pass on its exit code.

Standard library only, so the hooks run the same on Linux, macOS and Windows. Each hook runs as
`uv run --no-project python scripts/hooks/<name>.py`, never through a shell or a shebang.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def strip_prefix(paths: Sequence[str], prefix: str) -> list[str]:
    """Each path with a leading `prefix` removed, as bash's `${@#prefix}` does."""
    return [path.removeprefix(prefix) for path in paths]


def run(program: str, args: Sequence[str], cwd: Path | None = None) -> int:
    """Run `program` with `args` and return its exit code, or 127 if it is not on PATH.

    `shutil.which` finds the program the way a shell would: on Windows it also tries each
    extension in PATHEXT, so `pnpm` finds the `pnpm.cmd` that Corepack installs.
    """
    found = shutil.which(program)
    if found is None:
        print(f"{program} is not installed or not on PATH.", file=sys.stderr)
        return 127
    # A fixed program from PATH with a list of arguments, never a shell.
    return subprocess.run([found, *args], cwd=cwd, check=False).returncode  # noqa: S603
