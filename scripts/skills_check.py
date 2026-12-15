#!/usr/bin/env python3
"""Check the agent skills in .claude/skills/: each one true, short, and listed in AGENTS.md.

    uv run --no-project python scripts/skills_check.py

`just check-skills` runs it, so `just check` does too. Standard library only; it runs
`just --summary` once. It fails unless the skills folder holds only folders with a SKILL.md, and
each SKILL.md has front matter with `name` and `description` only, the fields the Agent Skills
format requires; a name equal to its folder's, 1 to 64 lowercase letters, digits and single
hyphens, as the format says; a description of one line, 100 to 300 characters (the format allows
1,024), with no `<` or `>`; a body of 40 to 90 lines with one `# ` heading; and real recipes,
paths and links, as scripts/skills_markdown.py checks. AGENTS.md's Skills section must list
every skill, as "- `name`: ...", and no other.

Source, checked 15 Dec 2026: https://agentskills.io/specification. Each problem prints `error:`
and `fix:` lines naming the file and line. Exit codes: 0 every skill passes, 1 a problem. See
docs/contributing/skills.md.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from skills_markdown import check_body, problem, scan

ROOT = Path(__file__).resolve().parent.parent
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
INSTALL = "uv run --no-project python scripts/install-just.py ~/.local/bin"


def check_meta(name: str, where: str, meta: list[tuple[int, str]]) -> list[str]:
    """The front matter's problems: a field other than name and description, a wrong name, and a
    description out of bounds."""
    found: list[str] = []
    fields: dict[str, tuple[int, str]] = {}
    for number, line in meta:
        key, _, value = line.partition(":")
        if key in ("name", "description") and key not in fields:
            fields[key] = (number, value.strip())
        else:
            what = "a second line" if line[:1].isspace() else f"the field {key!r}"
            fix = "keep only name: and description:, each on one line."
            found.append(problem(f"{where}:{number}", f"{what} isn't allowed here.", fix))
    at, title = fields.get("name", (1, ""))
    if title != name or not NAME.fullmatch(title) or len(title) > 64:
        error = f"the name {title!r} isn't the folder's, or breaks the format."
        fix = f"name it {name!r}: 1 to 64 lowercase letters, digits and single hyphens."
        found.append(problem(f"{where}:{at}", error, fix))
    at, text = fields.get("description", (1, ""))
    if not 100 <= len(text) <= 300 or "<" in text or ">" in text:
        error = f"the description is {len(text)} characters, or holds < or >."
        fix = "write the job, then 'Use when ...', in 100 to 300 characters, no angle brackets."
        found.append(problem(f"{where}:{at}", error, fix))
    return found


def check_skill(folder: Path, root: Path, recipes: set[str]) -> list[str]:
    path = folder / "SKILL.md"
    where = path.relative_to(root).as_posix()
    lines = path.read_text(encoding="utf-8").splitlines()
    ends = [index for index, line in enumerate(lines) if line == "---"][:2]
    if len(ends) < 2 or ends[0] != 0:
        fix = "start it with ---, then name: and description:, then ---."
        return [problem(f"{where}:1", "it has no front matter.", fix)]
    found = check_meta(folder.name, where, list(enumerate(lines[1 : ends[1]], start=2)))
    body = lines[ends[1] + 1 :]
    headings = [line for _, line, code in scan(body) if not code and line.startswith("# ")]
    if not 40 <= len(body) <= 90 or len(headings) != 1:
        error = f"the body is {len(body)} lines, with {len(headings)} '# ' headings."
        fix = "keep it 40 to 90 lines with one '# ' heading; move detail to a file it links."
        found.append(problem(f"{where}:{ends[1] + 2}", error, fix))
    return found + list(check_body(path, root, ends[1] + 1, recipes))


def listed(agents: Path) -> dict[str, int]:
    """The skills AGENTS.md's Skills section lists, each with its line."""
    names: dict[str, int] = {}
    inside = False
    for number, line in enumerate(agents.read_text(encoding="utf-8").splitlines(), start=1):
        inside = line == "## Skills" if line.startswith("## ") else inside
        if inside and (item := re.match(r"- `([^`]+)`", line)):
            names[item[1]] = number
    return names


def check(skills: Path, root: Path, agents: Path, recipes: set[str]) -> tuple[int, list[str]]:
    """How many skills there are, and every problem with them, checked against `recipes`."""
    found: list[str] = []
    folders = sorted(skills.iterdir()) if skills.is_dir() else []
    for entry in folders:
        if (entry / "SKILL.md").is_file():
            found += check_skill(entry, root, recipes)
        else:
            fix = "keep only folders holding a SKILL.md in the skills folder."
            found.append(problem(entry.relative_to(root).as_posix(), "it isn't a skill.", fix))
    names, lines = {entry.name for entry in folders}, listed(agents)
    for name in sorted(names - set(lines)):
        error, fix = f"its Skills section doesn't list {name}.", f"add - `{name}`: use it when ..."
        found.append(problem(agents.name, error, fix))
    for name in sorted(set(lines) - names):
        fix = "remove the line, or add the skill's folder."
        found.append(problem(f"{agents.name}:{lines[name]}", f"{name} isn't a skill.", fix))
    return len(folders), found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the agent skills in .claude/skills/.")
    parser.add_argument("--root", type=Path, default=ROOT, help="the repository to check")
    root, started, just = parser.parse_args(argv).root, time.perf_counter(), shutil.which("just")
    if just is None:
        print(problem("just", "it isn't on PATH.", f"install it: {INSTALL}"), file=sys.stderr)
        return 1
    command = [just, "--summary"]
    run = subprocess.run(command, cwd=root, capture_output=True, text=True, check=True)  # noqa: S603
    skills, agents = root / ".claude" / "skills", root / "AGENTS.md"
    count, found = check(skills, root, agents, set(run.stdout.split()))
    if found:
        print(*found, f"error: {len(found)} problem(s) in the skills.", sep="\n", file=sys.stderr)
        return 1
    print(f"Skills: {count}, checked and listed ({time.perf_counter() - started:.2f} s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
