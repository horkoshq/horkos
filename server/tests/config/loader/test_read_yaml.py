"""Reading horkos.yaml from disk: encodings, line endings, size, and the shape of the top."""

import re
from pathlib import Path

import pytest

from horkos.config import ConfigLoadError, KeyPath, Source
from horkos.config.loader.read_yaml import MAX_FILE_BYTES, read_value, read_yaml
from tests.config.loader.files import SHOWN, read, read_problems, write

REQUIRED = "project, operator, repos and agents"


def test_a_byte_order_mark_is_allowed(tmp_path: Path) -> None:
    document = read(tmp_path, b"\xef\xbb\xbfname: Acme\nport: 1\n")
    assert document.data == {"name": "Acme", "port": 1}
    assert document.origins[KeyPath(("name",))].key == Source.file(SHOWN, 1, 1)


@pytest.mark.parametrize("newline", [b"\r\n", b"\r"])
def test_crlf_and_cr_give_the_same_lines_as_lf(tmp_path: Path, newline: bytes) -> None:
    text = b"a: 1\nb:\n  c: |\n    one\n    two\nd: x\n"
    unix = read(tmp_path, text)
    other = read(tmp_path, text.replace(b"\n", newline))
    assert other.data == unix.data == {"a": 1, "b": {"c": "one\ntwo\n"}, "d": "x"}
    assert other.origins == unix.origins


def test_crlf_keeps_problem_positions(tmp_path: Path) -> None:
    assert read_problems(tmp_path, b"a: 1\r\nb: 2\r\na: 3\r\n") == [
        "horkos.yaml:3:1: a: This key is set twice, on lines 1 and 3. Keep one of them."
    ]


def test_text_that_isnt_utf8_is_refused_at_its_line(tmp_path: Path) -> None:
    assert read_problems(tmp_path, "a: 1\nname: Café\n".encode("latin-1")) == [
        "horkos.yaml:2:10: This line isn't UTF-8 text. Save as UTF-8."
    ]


def test_utf16_is_refused(tmp_path: Path) -> None:
    assert read_problems(tmp_path, "a: 1\n".encode("utf-16")) == [
        "horkos.yaml:1:1: This line isn't UTF-8 text. Save as UTF-8."
    ]


def test_a_file_over_the_size_cap_is_refused(tmp_path: Path) -> None:
    text = b"a: " + b"x" * (MAX_FILE_BYTES - 3) + b"\n"
    assert len(text) == MAX_FILE_BYTES + 1
    assert read_problems(tmp_path, text) == [
        "horkos.yaml is larger than 1 MiB, the most horkos.yaml can be. Keep only settings in "
        "it, and put long text, such as role prompts, in role files."
    ]
    assert read(tmp_path, text[:3] + text[4:]).data["a"] == "x" * (MAX_FILE_BYTES - 4)


def test_a_file_that_cant_be_read_says_so(tmp_path: Path) -> None:
    with pytest.raises(ConfigLoadError) as caught:
        read_yaml(tmp_path / "gone.yaml", shown_as=SHOWN)
    assert [problem.code for problem in caught.value.problems] == ["file_unreadable"]
    assert str(caught.value).startswith("horkos.yaml can't be read: ")
    assert str(caught.value).endswith(". Check that the file exists and that you can read it.")


@pytest.mark.parametrize("text", ["", "\n\n", "# only a comment\n", "---\n", "~\n", "---\n...\n"])
def test_an_empty_file_names_the_required_sections(tmp_path: Path, text: str) -> None:
    assert read_problems(tmp_path, text) == [
        f"horkos.yaml:1:1: horkos.yaml is empty. Add version: 2 and the sections it needs: "
        f"{REQUIRED}."
    ]


@pytest.mark.parametrize(
    ("text", "kind", "column"),
    [("- project\n- agents\n", "a list", 1), ("# note\n  just text\n", "a single value", 3)],
)
def test_the_top_must_be_a_mapping(tmp_path: Path, text: str, kind: str, column: int) -> None:
    line = 1 if text.startswith("-") else 2
    assert read_problems(tmp_path, text) == [
        f"horkos.yaml:{line}:{column}: The top of horkos.yaml must be a mapping of sections, "
        f"but it's {kind}. Start each section at the left edge, as name: value, such as project:."
    ]


@pytest.mark.parametrize("version", ["1.1", "1.3", "2.0", "x"])
def test_only_yaml_1_2_is_read(tmp_path: Path, version: str) -> None:
    assert read_problems(tmp_path, f"# head\n%YAML {version}\n---\na: yes\n") == [
        f"horkos.yaml:2:1: This line asks for YAML {version}, but horkos.yaml is read as YAML "
        "1.2. Remove the %YAML line."
    ]


def test_a_yaml_1_2_line_is_allowed(tmp_path: Path) -> None:
    assert read(tmp_path, "%YAML 1.2\n---\na: yes\nb: 010\n").data == {"a": "yes", "b": 10}


def test_a_control_character_is_refused_at_its_position(tmp_path: Path) -> None:
    assert read_problems(tmp_path, "a: 1\nname: Ac\x07me\n") == [
        "horkos.yaml:2:9: This line holds the character U+0007, which YAML doesn't allow. "
        "Remove it. Inside double quotes, write it as an escape, such as \\t for a tab."
    ]


def test_the_file_is_read_as_written(tmp_path: Path) -> None:
    file = write(tmp_path, "a: 1\n", roles=())
    assert read_yaml(file, shown_as=file).origins[KeyPath(("a",))].key == Source.file(file, 1, 1)


@pytest.mark.parametrize(
    ("text", "value"),
    [("8800", 8800), ("true", True), ('"8800"', "8800"), ("'on'", "on"), ("", None), ("[1]", [1])],
)
def test_read_value_reads_one_value_by_the_files_rules(text: str, value: object) -> None:
    assert read_value(text) == value


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("'8800", "A quote opened here is never closed. Add the closing quote."),
        ("\x07", "This line holds the character U+0007, which YAML doesn't allow."),
        (
            "!!str 8800",
            "!!str is a YAML tag, and horkos.yaml can't use tags: it holds plain data only.",
        ),
    ],
)
def test_read_value_says_why_text_isnt_one_value(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        read_value(text)
