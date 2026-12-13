#!/usr/bin/env python3
"""Copy the role library into the package and the examples, and write its docs pages.

The role library is templates/roles/ at the repository root: one Markdown file per role, the
only place its text is edited. Three things are written from it:

- server/src/horkos/templates/data/roles/: every role, byte for byte, so the wheel ships the
  library. A copy whose role was removed is removed too.
- examples/<name>/roles/: the library roles each example uses, byte for byte, so the examples
  never drift from the library. A role an example writes for itself isn't in EXAMPLES, so it's
  left alone.
- docs/reference/roles/: the Role library page, a table from each role's front matter, one page
  per role with its full text, and the folder's nav.

Every file it writes is listed in .horkos/generated.txt with this command, so `horkos check
generated` fails when a copy or a page no longer matches the library. It reads front matter
through horkos.templates, by the same rules the product uses, so it runs in the server project:

    uv run --project server --locked python scripts/copy-roles.py
"""

import json
import shutil
import sys
from pathlib import Path, PurePath

from horkos.config import ConfigLoadError
from horkos.templates import FrontMatter, split_role

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = ROOT / "templates" / "roles"
PACKAGE = ROOT / "server" / "src" / "horkos" / "templates" / "data" / "roles"
DOCS = ROOT / "docs" / "reference" / "roles"
SOURCE_URL = "https://github.com/horkoshq/horkos/blob/main/templates/roles/"
HEADER = "Written by scripts/copy-roles.py from templates/roles/. Don't edit it: run the script."

# The roles in the order the docs list them: coordinating, building, then reviewing.
ORDER = (
    "coordinator",
    "builder",
    "backend-builder",
    "frontend-builder",
    "data-builder",
    "platform",
    "test-engineer",
    "reviewer",
    "security-reviewer",
    "accessibility-reviewer",
    "docs-writer",
    "docs-editor",
    "fact-checker",
)

# The library roles each example copies. A role an example writes for itself is not listed.
EXAMPLES = {
    "solo": ("coordinator", "builder", "reviewer"),
    "product-team": (
        "coordinator",
        "backend-builder",
        "frontend-builder",
        "data-builder",
        "platform",
        "test-engineer",
        "reviewer",
        "security-reviewer",
        "accessibility-reviewer",
        "docs-writer",
    ),
    "docs-only": ("docs-writer", "fact-checker"),
}


def fail(message: str, fix: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    print(f"fix: {fix}", file=sys.stderr)
    return 1


def read_library() -> dict[str, FrontMatter]:
    """Each role's front matter, by name, in ORDER. Raises ValueError on any problem."""
    found = sorted(path.stem for path in LIBRARY.glob("*.md"))
    if sorted(ORDER) != found:
        raise ValueError(f"templates/roles/ holds {found}, but ORDER lists {sorted(ORDER)}.")
    roles: dict[str, FrontMatter] = {}
    for name in ORDER:
        text = (LIBRARY / f"{name}.md").read_text(encoding="utf-8")
        split = split_role(text, PurePath("templates", "roles", f"{name}.md"))
        if split.front_matter is None:
            raise ValueError(str(ConfigLoadError(split.problems)))
        roles[name] = split.front_matter
    return roles


def copy_files() -> None:
    PACKAGE.mkdir(parents=True, exist_ok=True)
    for stale in PACKAGE.glob("*.md"):
        if not (LIBRARY / stale.name).is_file():
            stale.unlink()
    for name in ORDER:
        shutil.copyfile(LIBRARY / f"{name}.md", PACKAGE / f"{name}.md")
    for example, names in EXAMPLES.items():
        target = ROOT / "examples" / example / "roles"
        target.mkdir(parents=True, exist_ok=True)
        for name in names:
            shutil.copyfile(LIBRARY / f"{name}.md", target / f"{name}.md")


def yes_no(value: bool) -> str:
    return "yes" if value else "no"


def index_page(roles: dict[str, FrontMatter]) -> str:
    rows = "\n".join(
        f"| [{role.title}]({name}.md) | {role.summary} | {role.suggested_preset} "
        f"| {yes_no(role.reviews)} |"
        for name, role in roles.items()
    )
    return f"""---
title: Role library
description: "The role files Horkos ships: what each role does, the preset it suggests, and whether it reviews."
---

<!-- {HEADER} -->

# Role library

Each agent follows a role file: Markdown that tells it what its job is. Horkos ships these
roles, written as job descriptions for a capable new teammate. Copy the ones your team needs
into your project's `roles/` folder, name them from `agents` in `horkos.yaml`, and edit them to
fit. Their `{{{{ }}}}` variables are filled in for each agent: see
[Role files](../role-files.md). The
[examples](../../get-started/examples/index.md) show three teams built from them.

| Role | What it does for the team | Suggested preset | Reviews |
| --- | --- | --- | --- |
{rows}

**Suggested preset** is the preset the role is written to run at. `models.roles` in
`horkos.yaml` sets it: see [Models and effort](../../get-started/configuration.md#models-and-effort).
**Reviews** marks a role whose job is reviewing, which review policy reads in a later release.
"""


def role_page(name: str, role: FrontMatter) -> str:
    text = (LIBRARY / f"{name}.md").read_text(encoding="utf-8")
    body = split_role(text, PurePath(f"{name}.md")).body.strip("\n")
    return f"""---
title: {role.title}
description: {json.dumps(role.summary)}
---

<!-- {HEADER} -->

# {role.title}

{role.summary}

Suggested preset: **{role.suggested_preset}**. Reviews: **{yes_no(role.reviews)}**.
The file is [templates/roles/{name}.md]({SOURCE_URL}{name}.md); the text below is its body, the
part the agent gets, with `{{{{ }}}}` variables shown as written.

---

{body}
"""


def nav(roles: dict[str, FrontMatter]) -> str:
    entries = "\n".join(f"  - {json.dumps(role.title)}: {name}.md" for name, role in roles.items())
    return f"# {HEADER}\nnav:\n  - index.md\n{entries}\n"


def write_docs(roles: dict[str, FrontMatter]) -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    for stale in DOCS.glob("*.md"):
        if stale.stem != "index" and stale.stem not in roles:
            stale.unlink()
    pages = {"index.md": index_page(roles), ".nav.yml": nav(roles)}
    pages |= {f"{name}.md": role_page(name, role) for name, role in roles.items()}
    for file, text in pages.items():
        (DOCS / file).write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    try:
        roles = read_library()
    except ValueError as error:
        return fail(str(error), "make templates/roles/ and ORDER match, then run this again.")
    copy_files()
    write_docs(roles)
    return 0


if __name__ == "__main__":
    sys.exit(main())
