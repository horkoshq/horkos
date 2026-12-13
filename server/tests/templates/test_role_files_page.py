"""The Role files reference page: its variables table names every variable, and its sample is
what horkos roles check prints for the three mistakes it shows."""

import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.templates import VARIABLES
from tests.templates.rooms import library_role, posix, project

PAGE = Path(__file__).resolve().parents[3] / "docs" / "reference" / "role-files.md"
pytestmark = pytest.mark.skipif(not PAGE.is_file(), reason="not run from a checkout")
SUMMARY = (
    "Reviews each unit at its exact commit for correctness, tests, security, performance, "
    "readability and style, with evidence for every single finding."
)


def page() -> str:
    return PAGE.read_text(encoding="utf-8")


def test_the_table_names_every_variable() -> None:
    table = re.findall(r"^\| (`\{\{ .*?) \|", page(), re.MULTILINE)
    named = re.findall(r"\{\{ ([a-z.]+) \}\}", " ".join(table))
    assert named == list(VARIABLES)


def test_the_sample_is_what_roles_check_prints(tmp_path: Path) -> None:
    (command, expected) = re.findall(r"```text\n\$ (.*?)\n(.*?)```", page(), re.DOTALL)[0]
    assert command == "horkos roles check"
    text = library_role("reviewer")
    text = re.sub(r"^summary: .*$", f"summary: {SUMMARY}", text, count=1, flags=re.MULTILINE)
    text = text.replace("{{ project.name }}", "{{ project.title }}", 1)
    text = text.replace("## You never\n\n", "")
    project(tmp_path, [("reviewer", "reviewer")], {"reviewer": text})
    result = CliRunner().invoke(app, ["roles", "check"], env={"COLUMNS": "80"})
    assert result.exit_code == 3
    assert posix(result.stdout + result.stderr) == expected
