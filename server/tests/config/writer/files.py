"""A horkos.yaml full of comments, written into a folder with its role file, for the writer's
tests."""

from pathlib import Path

CONFIG = """\
# yaml-language-server: $schema=https://horkoshq.github.io/horkos/schema/horkos.schema.json
# Acme's room.

version: 2  # The format of this file.

# The project, as the room shows it.
project:
  name: Acme  # Shown in the header.

operator:
  name: Dana Ortiz
  handle: dana  # Dana's handle.

repos:
  - id: acme
    path: ~/code/acme  # The main clone.

# The server the room runs on.
server:
  # The port it listens on.
  port: 8787  # The default.

  # Who can reach it.
  host: 127.0.0.1

agents:
  # Reviews every change.
  - id: reviewer
    role: roles/reviewer.md

# The end.
"""
"""A valid horkos.yaml with comments above keys, at the ends of lines and alone, and blank
lines between sections. Its one role file is roles/reviewer.md."""

ROLE = "You review every change.\n"


def write_config(folder: Path, text: str = CONFIG, newline: str = "\n") -> Path:
    """Write `text` as horkos.yaml in `folder`, with `newline` ending each line, and its role
    file. Returns the config's path."""
    (folder / "roles").mkdir(exist_ok=True)
    (folder / "roles" / "reviewer.md").write_bytes(ROLE.encode("utf-8"))
    file = folder / "horkos.yaml"
    file.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return file


def replaced(old: str, new: str, text: str = CONFIG) -> str:
    """`text` with `old`, which it holds once, replaced by `new`: what an edit should give."""
    assert text.count(old) == 1, old
    return text.replace(old, new)
