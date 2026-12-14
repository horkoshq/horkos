"""Loading horkos.yaml and dumping it untouched gives the same bytes. Every later edit relies on
it: a change shows only what the edit changed.

The first tests hold it for every file of the conformance corpus, written as block YAML and as
JSON on one line, and for the layouts a person might choose. The last ones pin what a round
trip still changes: each is accepted, and each is a change ruamel.yaml makes that this layer
can't undo.
"""

import io
import json
from pathlib import Path
from typing import Any

import pytest
from ruamel.yaml import YAML

from horkos.config import ConfigDocument, ConfigLoadError
from tests.config.schema.cases import CASES, Case


def block_yaml(data: object, mapping: int = 2, sequence: int = 4, offset: int = 2) -> str:
    yaml: Any = YAML(typ="rt")
    yaml.indent(mapping=mapping, sequence=sequence, offset=offset)
    # Never fold a long value onto a second line: the document layer writes a folded plain
    # value back on one line, which the config writer (P0.7-6) is to keep as written.
    yaml.width = 4096
    stream = io.StringIO()
    yaml.dump(data, stream)
    return stream.getvalue()


YAML_ESCAPES = {"\x85": "\\N", "\xa0": "\\_", "\u2028": "\\L", "\u2029": "\\P"}
"""The characters YAML has a short escape for, which ruamel.yaml writes them as."""


def as_json(data: object) -> str:
    """`data` as JSON on one line, which is YAML too, as a person writes it: each character
    that can be printed as itself, and the others escaped, with YAML's short escapes."""
    text = json.dumps(data, ensure_ascii=False)
    return "".join(
        char if char.isprintable() else YAML_ESCAPES.get(char, f"\\u{ord(char):04x}")
        for char in text
    )


def round_trip(folder: Path, text: str | bytes) -> str | bytes:
    """`text` written to horkos.yaml, loaded, and dumped as the file would be written."""
    file = folder / "horkos.yaml"
    if isinstance(text, str):
        file.write_bytes(text.encode("utf-8"))
    else:
        file.write_bytes(text)
    dumped = ConfigDocument.load(file).text()
    return dumped if isinstance(text, str) else dumped.encode("utf-8")


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_every_corpus_file_comes_back_byte_for_byte(case: Case, tmp_path: Path) -> None:
    if not case.data:
        pytest.skip("an empty file isn't a mapping, so it isn't edited")
    texts = [as_json(case.data)]
    block = block_yaml(case.data)
    # ruamel.yaml writes U+0085 into single quotes as itself, where it reads back as a line
    # break: that text doesn't hold the case's data, so it's no test of a round trip.
    safe: Any = YAML(typ="safe", pure=True)
    if safe.load(block) == case.data:
        texts.append(block)
    for text in texts:
        assert round_trip(tmp_path, text) == text


COMMENTED = """\
# yaml-language-server: $schema=https://horkoshq.github.io/horkos/schema/horkos.schema.json
# Acme's room.

version: 2  # The format of this file.
project:
  # The project's name, as the room shows it.
  name: "Acme"  # In double quotes.
operator: {name: 'Dana Ortiz', handle: dana}  # A flow mapping, in single quotes.


repos:
  - id: acme
    path: ~/code/acme
agents:
  # The first agent leads.
  - id: lead
    role: roles/lead.md
    coordinator: true

  - &builder
    id: builder  # An anchor no alias uses.
    role: roles/builder.md
engine:
  kind: claude-code
  runtime: docker
# The end.
"""


@pytest.mark.parametrize(
    "text",
    [
        COMMENTED,
        block_yaml({"version": 1, "project": {"name": "Acme"}, "agents": [{"id": "a"}]}, 2, 2, 0),
        block_yaml({"version": 1, "project": {"name": "Acme"}, "agents": [{"id": "a"}]}, 4, 6, 4),
        "%YAML 1.2\n---\nversion: 1\n",
        "---\nversion: 1\n...\n",
        "version: 1",
        "version: 1\n\n\n",
        "version: 1\nlong: " + "word " * 300 + "end\n",
        "version: 1\nrole: |\n  You review.\n  You never merge.\nnote: >-\n  folded\n  text\n",
        "version: 1\nnumbers: [0x1F, 0o17, 1e3, .inf, 010]\n",
        "version: 1\nbase: &base {host: '::1'}\nserver: *base\nport: &port 9000\n",
    ],
    ids=[
        "comments, quotes, flow, blank lines, anchors",
        "lists at the left edge",
        "four spaces",
        "a YAML directive",
        "document markers",
        "no final line break",
        "blank lines at the end",
        "a long line",
        "block text",
        "numbers as written",
        "anchors and aliases",
    ],
)
def test_a_layout_comes_back_byte_for_byte(text: str, tmp_path: Path) -> None:
    assert round_trip(tmp_path, text) == text


@pytest.mark.parametrize(
    "raw",
    [
        COMMENTED.replace("\n", "\r\n").encode(),
        COMMENTED.replace("\n", "\r").encode(),
        b"\xef\xbb\xbf" + COMMENTED.encode(),
        b"\xef\xbb\xbf" + COMMENTED.replace("\n", "\r\n").encode(),
    ],
    ids=["CRLF", "CR", "a byte order mark", "a byte order mark and CRLF"],
)
def test_line_endings_and_a_byte_order_mark_come_back(raw: bytes, tmp_path: Path) -> None:
    assert round_trip(tmp_path, raw) == raw


def test_a_document_can_be_dumped_twice(tmp_path: Path) -> None:
    (tmp_path / "horkos.yaml").write_text(COMMENTED, encoding="utf-8", newline="")
    document = ConfigDocument.load(tmp_path / "horkos.yaml")
    assert document.text() == document.text() == document.original == COMMENTED


def test_a_file_the_loader_refuses_is_refused_with_its_place(tmp_path: Path) -> None:
    (tmp_path / "horkos.yaml").write_text("version: 1\nversion: 2\n", encoding="utf-8", newline="")
    with pytest.raises(ConfigLoadError) as caught:
        ConfigDocument.load(tmp_path / "horkos.yaml")
    assert str(caught.value) == (
        "horkos.yaml:2:1: version: This key is set twice, on lines 1 and 2. Keep one of them."
    )


@pytest.mark.parametrize(
    ("text", "after"),
    [
        ("a: ~\nb: null\nc:\n", "a:\nb:\nc:\n"),
        ("a: True\nb: FALSE\n", "a: true\nb: false\n"),
        ("a: 1   \nb: 2\n", "a: 1\nb: 2\n"),
        ("a : 1\n", "a: 1\n"),
        ("a: one\n  two\n", "a: one two\n"),
        ("\n\na: 1\n", "\na: 1\n"),
        ("a:\n  - - 1\n    - 2\n", "a:\n  -   - 1\n      - 2\n"),
        ("a:\n  b: 1\nc:\n    d: 2\n", "a:\n  b: 1\nc:\n  d: 2\n"),
        ("a: 1\r\nb: 2\n", "a: 1\r\nb: 2\r\n"),
        ('{\n  "a": 1,\n  "b": [\n    2\n  ]\n}\n', '{"a": 1, "b": [2]}\n'),
        ('a: "\\u00c9coles"\n', 'a: "\u00c9coles"\n'),
        ('a: "Ac\\u0085me"\n', 'a: "Ac\\Nme"\n'),
        ("a: { b: 1 }\nc: [ 1, 2 ]\n", "a: {b: 1}\nc: [1, 2]\n"),
    ],
    ids=[
        "a null written ~ or null is left empty",
        "true and false are written in small letters",
        "spaces at the end of a line are removed",
        "a space before a colon is removed",
        "text over several lines without quotes is joined into one",
        "blank lines at the top become one",
        "a list right inside a list is indented again",
        "mixed indents take the first one",
        "mixed line endings take the first one",
        "a mapping or list in braces over several lines is joined into one",
        "an escaped character that can be printed is written as itself",
        "an escape YAML has a short form for is written short",
        "spaces just inside braces or brackets are removed",
    ],
)
def test_what_a_round_trip_still_changes(text: str, after: str, tmp_path: Path) -> None:
    assert round_trip(tmp_path, text) == after
