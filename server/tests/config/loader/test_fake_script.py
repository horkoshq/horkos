import os
import sys
from pathlib import Path, PurePath

import pytest

from horkos.config import ConfigLoadError
from horkos.config.loader.fake_script import read_fake_script
from horkos.engines.fake import FakeScript, Match, Rule, Say, Silent
from tests.config.loader.files import MINIMAL, load, problems

FAKE = MINIMAL + "engine:\n  kind: fake\n  script: fake.yaml\n"
SCRIPT_LINE = "horkos.yaml:15:11: engine.script"
SCRIPT = """\
rules:
  - when: {agent: reviewer}
    then: [silent]
default:
  - say: Hello.
"""
ACTIONS = "say, call, wait, notify, fail, silent or work_until_interrupted"


def with_script(folder: Path, text: str, name: str = "fake.yaml") -> None:
    (folder / name).write_text(text, encoding="utf-8", newline="\n")


def test_the_script_is_read_and_parsed(tmp_path: Path) -> None:
    with_script(tmp_path, SCRIPT)
    loaded = load(tmp_path, FAKE)
    assert loaded.fake_script == FakeScript(
        rules=(Rule(when=Match(agent="reviewer"), then=(Silent(),)),), default=(Say("Hello."),)
    )


def test_no_script_means_none(tmp_path: Path) -> None:
    assert load(tmp_path, MINIMAL + "engine:\n  kind: fake\n").fake_script is None
    assert load(tmp_path).fake_script is None


def test_each_mistake_is_placed_at_its_line_in_the_script(tmp_path: Path) -> None:
    with_script(
        tmp_path,
        "rules:\n  - when: {turn: 0}\n    then:\n      - shout: hi\ndefault:\n  - say: '{name}'\n",
    )
    assert problems(tmp_path, FAKE) == [
        "fake.yaml:2:18: rules[0].when.turn: turn counts from 1, not 0.",
        f"fake.yaml:4:9: rules[0].then[0]: shout isn't an action: use {ACTIONS}.",
        "fake.yaml:6:10: default[0].say: {name} isn't a placeholder: use {agent}, {input}, "
        "{turn} or {last_result}, or write {{ and }} for braces.",
    ]


def test_a_missing_key_is_placed_at_the_nearest_key_above_it(tmp_path: Path) -> None:
    with_script(tmp_path, "rules:\n  - when: {agent: reviewer}\n")
    assert problems(tmp_path, FAKE) == [
        "fake.yaml:2:5: rules[0].then: Give a list of one or more actions here, not nothing."
    ]


def test_an_empty_script_is_placed_at_its_first_line(tmp_path: Path) -> None:
    with_script(tmp_path, "# Nothing yet.\n")
    assert problems(tmp_path, FAKE) == [
        "fake.yaml:1:1: The script is empty: give it rules, a default, or both."
    ]


def test_the_script_is_read_by_horkos_yamls_rules(tmp_path: Path) -> None:
    with_script(tmp_path, "default: !shout [silent]\n")
    assert problems(tmp_path, FAKE) == [
        "fake.yaml:1:10: !shout is a YAML tag, and fake.yaml can't use tags: it holds plain "
        "data only. Remove !shout. To keep a value as text, put it in quotes."
    ]


def test_a_missing_script_points_at_its_line(tmp_path: Path) -> None:
    assert problems(tmp_path, FAKE) == [
        f"{SCRIPT_LINE}: The fake engine script fake.yaml doesn't exist. It's read from "
        f"{tmp_path}. Create it, or correct the path."
    ]


def test_a_folder_isnt_a_script(tmp_path: Path) -> None:
    (tmp_path / "fake.yaml").mkdir()
    assert problems(tmp_path, FAKE) == [
        f"{SCRIPT_LINE}: fake.yaml is a folder, not a file. Point script at a YAML file."
    ]


@pytest.mark.skipif(sys.platform == "win32", reason="named pipes need a POSIX system")
def test_a_script_must_be_a_regular_file(tmp_path: Path) -> None:
    if sys.platform != "win32":  # Type checkers read os for each system: Windows has no mkfifo.
        os.mkfifo(tmp_path / "fake.yaml")
    assert problems(tmp_path, FAKE) == [
        f"{SCRIPT_LINE}: fake.yaml isn't a file. Point script at a YAML file."
    ]


def test_a_script_linked_from_outside_the_folder_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside.yaml"
    outside.write_text(SCRIPT, encoding="utf-8")
    folder = tmp_path / "acme"
    folder.mkdir()
    try:
        (folder / "fake.yaml").symlink_to(outside)
    except OSError as error:  # Windows without Developer Mode or admin rights.
        pytest.skip(f"can't make a symlink here: {error}")
    assert problems(folder, FAKE) == [
        f"{SCRIPT_LINE}: fake.yaml is a link to {outside.resolve()}, outside the folder that "
        "holds horkos.yaml. Copy the file into that folder, or link inside it."
    ]


def test_a_script_on_an_invalid_engine_isnt_read(tmp_path: Path) -> None:
    text = MINIMAL + "engine:\n  kind: fake\n  script: fake.yaml\n  time_scale: fast\n"
    assert [line.split(": ")[1] for line in problems(tmp_path, text)] == ["engine.time_scale"]


def test_read_fake_script_reads_one_file(tmp_path: Path) -> None:
    with_script(tmp_path, SCRIPT, "demo.yml")
    script = read_fake_script(tmp_path / "demo.yml", shown_as=PurePath("demo.yml"))
    assert script.default == (Say("Hello."),)
    with_script(tmp_path, "rules: 3\n", "bad.yml")
    with pytest.raises(ConfigLoadError) as raised:
        read_fake_script(tmp_path / "bad.yml", shown_as=PurePath("bad.yml"))
    assert str(raised.value) == "bad.yml:1:8: rules: rules must be a list of rules, not a number."


def test_a_script_over_1_mib_is_refused(tmp_path: Path) -> None:
    with_script(tmp_path, "#" * (1024 * 1024 + 1))
    assert problems(tmp_path, FAKE) == [
        "fake.yaml is larger than 1 MiB, the most fake.yaml can be. Split it, or make it shorter."
    ]


def test_each_files_problems_stay_together(tmp_path: Path) -> None:
    with_script(tmp_path, "default:\n  - shout: hi\n")
    text = FAKE.replace("handle: dana", "handle: Dana")
    assert [line.split(": ")[0] for line in problems(tmp_path, text)] == [
        "horkos.yaml:6:11",
        "fake.yaml:2:5",
    ]
