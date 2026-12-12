"""Syntax errors, each as one problem at its line and column, in plain words."""

from pathlib import Path

import pytest

from tests.config.loader.files import read_problems


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "name: Acme: west\n",
            "horkos.yaml:1:11: A value can't hold another key on the same line. If the value "
            "holds ': ', put it in quotes, such as name: 'Acme: west'. Otherwise, move the key "
            "to its own line.",
        ),
        (
            "server:\n\tport: 1\n",
            "horkos.yaml:2:1: A tab indents this line, and YAML indents with spaces only. "
            "Replace the tab with spaces.",
        ),
        (
            "a: 1\nname: 'Acme\nport: 1\n",
            "horkos.yaml:2:7: A quote opened here is never closed. Add the closing quote.",
        ),
        (
            'name: "Acme\n',
            "horkos.yaml:1:7: A quote opened here is never closed. Add the closing quote.",
        ),
        (
            "a: 1\nproject\nb: 2\n",
            "horkos.yaml:2:1: This line has no colon, so it's neither a key nor a list item. "
            "Add a colon after the key, such as name: Acme.",
        ),
        (
            "server:\n  host: ::1\n port: 1\n",
            "horkos.yaml:3:2: This line is indented differently from the lines around it. "
            "Line it up with the other keys at its level, using spaces.",
        ),
        (
            "a: [1, 2\nb: 3\n",
            "horkos.yaml:1:4: A list opened with [ here isn't closed. "
            "Add ] after its last item, with a comma between items.",
        ),
        (
            "a: {x: 1\n",
            "horkos.yaml:1:4: A mapping opened with { here isn't closed. "
            "Add } after its last key, with a comma between keys.",
        ),
        (
            'name: "C:\\code"\n',
            "horkos.yaml:1:11: This double-quoted value has a backslash before a character that "
            "isn't an escape. Write \\\\ for a backslash, or use single quotes, which have no "
            "escapes.",
        ),
        (
            "a: 1\nagents: [lead,\n",
            "horkos.yaml:3:1: The file ends inside a list opened with [ or a mapping opened "
            "with {. Close it with ] or }.",
        ),
        (
            "agents: -\n",
            "horkos.yaml:1:9: A list item can't start on the same line as its key. "
            "Move the - to the next line, indented under the key.",
        ),
    ],
)
def test_a_syntax_error_is_worded_at_its_place(tmp_path: Path, text: str, expected: str) -> None:
    assert read_problems(tmp_path, text) == [expected]


def test_any_other_syntax_error_keeps_the_parsers_reason(tmp_path: Path) -> None:
    assert read_problems(tmp_path, "a: &\n") == [
        "horkos.yaml:1:5: YAML can't read this line: expected alphabetic or numeric character, "
        "but found '\\n'. Check the quotes, colons and indentation here and on the line above."
    ]


def test_a_syntax_error_stops_before_any_other_problem(tmp_path: Path) -> None:
    assert len(read_problems(tmp_path, "a: !x 1\na: 2\nb: [\n")) == 1
