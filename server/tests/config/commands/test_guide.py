"""The Configuration guide's minimal example loads, and its sample output is what the commands
print in an 80-column terminal, so the page can't drift from them."""

import re
import shlex
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.config import SCHEMA_URL, load_config

GUIDE = Path(__file__).resolve().parents[4] / "docs" / "get-started" / "configuration.md"
TEXT = GUIDE.read_text(encoding="utf-8")
SAMPLES = re.findall(r"```text\n\$ (.*?)\n(.*?)```", TEXT, re.DOTALL)
runner = CliRunner()
SERVER = "server:\n  # Another app uses 8787.\n  port: 8790  # Free on Dana's machine.\n"
"""The section the set and unset samples' file ends with, as the guide says."""


def minimal_example() -> str:
    block = re.search(r"## A minimal file\n\n```yaml\n(.*?)```", TEXT, re.DOTALL)
    assert block is not None
    return block[1]


def write(folder: Path, text: str) -> None:
    (folder / "roles").mkdir(exist_ok=True)
    (folder / "roles" / "reviewer.md").write_text("You review.\n", encoding="utf-8")
    (folder / "horkos.yaml").write_text(text, encoding="utf-8")


def test_the_guide_is_short() -> None:
    # 240 since the Role files section (P0.10-2); the details are in reference/role-files.md.
    # 255 since the Logs section (P1.1-5); the details are in guides/logs.md.
    # 275 since the Repositories section (P1.2-1); the details are in reference/repositories.md.
    assert len(TEXT.splitlines()) < 275


def test_the_minimal_example_starts_with_the_editor_comment_and_loads(tmp_path: Path) -> None:
    text = minimal_example()
    assert text.splitlines()[0] == f"# yaml-language-server: $schema={SCHEMA_URL}"
    write(tmp_path, text)
    loaded = load_config(environ={}, cwd=tmp_path)
    assert [agent.id for agent in loaded.config.agents] == ["reviewer"]


@pytest.mark.parametrize(("command", "expected"), SAMPLES, ids=[c for c, _ in SAMPLES])
def test_each_sample_is_what_the_command_prints(
    command: str, expected: str, tmp_path: Path
) -> None:
    text = minimal_example()
    if "80000" in command:  # The sample with three problems: two in the file, one variable.
        text = text.replace("handle: dana", "handle: Dana")
        text = text.replace("roles/reviewer.md", "roles\\reviewer.md")
    if " set " in command or " unset " in command:  # The samples that change the file.
        text += SERVER
    write(tmp_path, text)
    words = shlex.split(command)
    variables = [word for word in words if word.startswith("HORKOS_")]
    env = dict(word.split("=", 1) for word in variables) | {"COLUMNS": "80"}
    args = words[len(variables) + 1 :]  # After the variables and the word horkos.
    result = runner.invoke(app, args, env=env)
    assert result.stdout + result.stderr == expected
