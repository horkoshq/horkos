"""Building plain data from YAML: tags, duplicate keys, aliases, caps and positions."""

from pathlib import Path

import pytest

from horkos.config import KeyPath, Source
from horkos.config.loader.yaml_data import MAX_DEPTH, MAX_NODES
from tests.config.loader.files import SHOWN, read, read_problems


def at(line: int, column: int) -> Source:
    return Source.file(SHOWN, line, column)


def test_values_are_plain_data_by_yaml_1_2(tmp_path: Path) -> None:
    text = """\
a: yes
b: 010
c: 3.10
d: ~
e: '3.10'
f: [1, 0x1F, true, null]
g: {h: 2026-12-12}
i: |
  two
  lines
"""
    assert read(tmp_path, text).data == {
        "a": "yes",
        "b": 10,
        "c": 3.1,
        "d": None,
        "e": "3.10",
        "f": [1, 31, True, None],
        "g": {"h": "2026-12-12"},
        "i": "two\nlines\n",
    }


def test_every_key_and_value_has_its_position(tmp_path: Path) -> None:
    text = "server:\n  port: 8800\nagents:\n  - id: lead\n    role: roles/lead.md\n"
    origins = read(tmp_path, text).origins
    assert {str(path): (o.key, o.value) for path, o in origins.items()} == {
        "": (at(1, 1), at(1, 1)),
        "server": (at(1, 1), at(2, 3)),
        "server.port": (at(2, 3), at(2, 9)),
        "agents": (at(3, 1), at(4, 3)),
        "agents[0]": (at(4, 5), at(4, 5)),
        "agents[0].id": (at(4, 5), at(4, 9)),
        "agents[0].role": (at(5, 5), at(5, 11)),
    }


def test_an_unquoted_value_keeps_its_text(tmp_path: Path) -> None:
    origins = read(tmp_path, "a: 3.10\nb: '3.10'\nc: 0x1F\nd:\n").origins
    assert [origins[KeyPath((key,))].plain for key in "abcd"] == ["3.10", None, "0x1F", ""]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "name: !!str 3\n",
            "horkos.yaml:1:7: !!str is a YAML tag, and horkos.yaml can't use tags: it holds plain "
            "data only. Remove !!str. To keep a value as text, put it in quotes.",
        ),
        (
            "name: !!python/object:os.system ls\n",
            "horkos.yaml:1:7: !!python/object:os.system is a YAML tag, and horkos.yaml can't use "
            "tags: it holds plain data only. Remove !!python/object:os.system. To keep a value as "
            "text, put it in quotes.",
        ),
        (
            "name: ! 12\n",
            "horkos.yaml:1:7: ! is a YAML tag, and horkos.yaml can't use tags: it holds plain data "
            "only. Remove !. To keep a value as text, put it in quotes.",
        ),
        (
            "list: !set [a]\n",
            "horkos.yaml:1:7: !set is a YAML tag, and horkos.yaml can't use tags: it holds plain "
            "data only. Remove !set. To keep a value as text, put it in quotes.",
        ),
        (
            "name: &a !foo x\n",
            "horkos.yaml:1:7: !foo is a YAML tag, and horkos.yaml can't use tags: it holds plain "
            "data only. Remove !foo. To keep a value as text, put it in quotes.",
        ),
    ],
)
def test_a_tag_is_refused_at_its_position(tmp_path: Path, text: str, expected: str) -> None:
    assert read_problems(tmp_path, text) == [expected]


def test_every_tag_and_duplicate_is_reported(tmp_path: Path) -> None:
    text = "server:\n  port: 1\n  host: !x a\n  port: 2\nb: !y 1\nserver: 3\n"
    assert read_problems(tmp_path, text) == [
        "horkos.yaml:3:9: !x is a YAML tag, and horkos.yaml can't use tags: it holds plain data "
        "only. Remove !x. To keep a value as text, put it in quotes.",
        "horkos.yaml:4:3: server.port: This key is set twice, on lines 2 and 4. Keep one of them.",
        "horkos.yaml:5:4: !y is a YAML tag, and horkos.yaml can't use tags: it holds plain data "
        "only. Remove !y. To keep a value as text, put it in quotes.",
        "horkos.yaml:6:1: server: This key is set twice, on lines 1 and 6. Keep one of them.",
    ]


def test_aliases_repeat_their_anchor_and_keep_where_they_are_used(tmp_path: Path) -> None:
    text = "base: &base\n  host: ::1\n  port: 8800\nserver: *base\nname: &n Acme\nother: *n\n"
    document = read(tmp_path, text)
    assert document.data["server"] == {"host": "::1", "port": 8800}
    assert document.data["other"] == "Acme"
    server = document.origins[KeyPath(("server",))]
    assert (server.key, server.value) == (at(4, 1), at(4, 9))
    # Inside the alias, each key is where the anchor's text writes it.
    assert document.origins[KeyPath(("server", "port"))].value == at(3, 9)
    assert document.origins[KeyPath(("other",))].plain == "Acme"


def test_a_merge_key_is_refused(tmp_path: Path) -> None:
    text = "base: &base\n  port: 1\nserver:\n  <<: *base\n"
    assert read_problems(tmp_path, text) == [
        "horkos.yaml:4:3: << merge keys are YAML 1.1, and horkos.yaml is read as YAML 1.2. "
        "Write the keys out, or use an alias for the whole value, such as server: *base."
    ]


def test_an_alias_needs_its_anchor_above_it(tmp_path: Path) -> None:
    assert read_problems(tmp_path, "server: *base\nbase: &base {}\n") == [
        "horkos.yaml:1:9: server: The alias *base names no anchor above it. "
        "Add &base to the value it should repeat, above this line."
    ]


def test_an_alias_inside_its_own_anchor_is_refused(tmp_path: Path) -> None:
    assert read_problems(tmp_path, "a: &loop [1, *loop]\n") == [
        "horkos.yaml:1:14: a[1]: The alias *loop is inside the value that &loop names, "
        "so it never ends. Remove the alias."
    ]


def test_nested_aliases_stop_at_the_value_cap(tmp_path: Path) -> None:
    # Nine lines that would grow to 10^9 values. Lines 1 to 4 hold 12,345 values with the top
    # mapping; each *a3 on line 5 adds 11,111, so the eighth one, at column 45, passes the cap.
    lines = ["a0: &a0 [x, x, x, x, x, x, x, x, x, x]"]
    lines += [f"a{n}: &a{n} [{', '.join([f'*a{n - 1}'] * 10)}]" for n in range(1, 9)]
    assert read_problems(tmp_path, "\n".join(lines) + "\n") == [
        f"horkos.yaml:5:45: This file holds more than {MAX_NODES:,} values once its aliases are "
        "repeated. Use fewer aliases, or write the values out."
    ]


@pytest.mark.parametrize(("padding", "reads"), [(98, True), (99, False)])
def test_the_value_cap_counts_every_value(tmp_path: Path, padding: int, reads: bool) -> None:
    # The top mapping 1, a's list of 99 items 100, b's list 1, 998 aliases of a 99,800, and
    # the padding: exactly MAX_NODES with 98, one over with 99.
    anchored = ", ".join(["x"] * 99)
    items = ", ".join(["*a"] * 998 + ["1"] * padding)
    text = f"a: &a [{anchored}]\nb: [{items}]\n"
    if reads:
        items_read = read(tmp_path, text).data["b"]
        assert isinstance(items_read, list)
        assert len(items_read) == 998 + padding
    else:
        [problem] = read_problems(tmp_path, text)
        assert f"more than {MAX_NODES:,} values" in problem


def test_nesting_stops_at_the_depth_cap(tmp_path: Path) -> None:
    text = "a: " + "[" * MAX_DEPTH + "]" * MAX_DEPTH + "\n"
    assert read_problems(tmp_path, text) == [
        f"horkos.yaml:1:{3 + MAX_DEPTH}: a{'[0]' * (MAX_DEPTH - 1)}: Values here are nested more "
        f"than {MAX_DEPTH} levels deep. Flatten it: horkos.yaml needs only a few levels."
    ]


@pytest.mark.parametrize(("text", "column"), [("? [a, b]\n: c\n", 3), ("&k a: 1\n*k : 2\n", 1)])
def test_a_key_must_be_plain_text(tmp_path: Path, text: str, column: int) -> None:
    line = 1 if text.startswith("?") else 2
    assert read_problems(tmp_path, text) == [
        f"horkos.yaml:{line}:{column}: A key here is a list, a mapping or an alias, not plain "
        "text. Write each key as plain text, such as port:."
    ]


def test_a_second_document_is_refused(tmp_path: Path) -> None:
    assert read_problems(tmp_path, "a: 1\n---\nb: 2\n") == [
        "horkos.yaml:2:1: horkos.yaml holds more than one YAML document. "
        "Keep the first: remove this --- line and everything after it."
    ]
