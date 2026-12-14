"""Version 1 to 2: paths.checkout becomes the first entry of repos, with its comments, and the
old examples become the new ones apart from the repos added on purpose."""

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.config import (
    CURRENT_VERSION,
    MIGRATIONS,
    ConfigDocument,
    ConfigLoadError,
    load_config,
    migrate,
)
from horkos.config.migrations.v1_to_v2 import MIGRATION, id_for

FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).resolve().parents[4]
EXAMPLES = ROOT / "examples"
NAMES = ("solo", "product-team", "docs-only")
HEAD = "version: 1\nproject:\n  name: Acme\noperator:\n  name: Dana Ortiz\n  handle: dana\n"
AGENTS = "agents:\n  - id: reviewer\n    role: roles/reviewer.md\n"
runner = CliRunner()


@pytest.fixture(autouse=True)
def no_horkos_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """No HORKOS_ variable from outside reaches the command, apart from the state home."""
    for name in list(os.environ):
        if name.upper().startswith("HORKOS_") and name.upper() != "HORKOS_STATE_HOME":
            monkeypatch.delenv(name)


def migrated(folder: Path, text: str) -> str:
    """`text`, written as horkos.yaml in `folder`, migrated in memory."""
    file = folder / "horkos.yaml"
    file.write_text(text, encoding="utf-8", newline="")
    document = ConfigDocument.load(file)
    migrate(document)
    return document.text()


def read(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def test_the_registry_has_this_one_step() -> None:
    """Version 2 is reached by one step from version 1, described in one plain line."""
    assert CURRENT_VERSION == 2
    assert MIGRATIONS == (MIGRATION,)
    assert MIGRATION.from_version == 1
    assert MIGRATION.description == "Move paths.checkout into repos"


def test_the_fixture_migrates_exactly_comments_included(tmp_path: Path) -> None:
    """The checkout's lead and end-of-line comments move with it into the repo entry; paths
    keeps state, its own comment and the blank lines around it."""
    expected = read(FIXTURES / "commented-v2.yaml")
    assert migrated(tmp_path, read(FIXTURES / "commented-v1.yaml")) == expected
    assert "    # The clone the agents work in.\n    path: ~/code/Acme Shop  # Mine" in expected


def test_state_is_kept(tmp_path: Path) -> None:
    """paths stays, with state alone, after repos."""
    text = HEAD + "paths:\n  checkout: ~/code/acme\n  state: ~/state\n" + AGENTS
    assert migrated(tmp_path, text) == HEAD.replace("version: 1", "version: 2") + (
        "repos:\n  - id: acme\n    path: ~/code/acme\npaths:\n  state: ~/state\n" + AGENTS
    )


def test_a_checkout_alone_takes_paths_with_it(tmp_path: Path) -> None:
    """With checkout its only key, paths goes, and repos takes its place in the file."""
    text = HEAD + "paths:\n  # The clone.\n  checkout: ~/code/acme  # Mine.\n" + AGENTS
    assert migrated(tmp_path, text) == HEAD.replace("version: 1", "version: 2") + (
        "repos:\n  - id: acme\n    # The clone.\n    path: ~/code/acme  # Mine.\n" + AGENTS
    )


def test_the_path_is_kept_exactly_as_written(tmp_path: Path) -> None:
    """The checkout's value is copied as written, quotes and trailing slash included."""
    text = HEAD + "paths:\n  checkout: '~/code/My Shop_2/'\n" + AGENTS
    result = migrated(tmp_path, text)
    assert "  - id: my-shop-2\n    path: '~/code/My Shop_2/'\n" in result


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("~/src/acme-commerce", "acme-commerce"),
        ("~/code/My Shop_2/", "my-shop-2"),
        ("~/src/Acme Commerce/", "acme-commerce"),
        ("C:\\code\\2024_Site", "site"),
        ("C:\\code\\acme\\", "acme"),
        ("~", "repo"),
        ("/", "repo"),
        ("~/2024", "repo"),
        ("~/src/" + "abcdefghi-" * 4, "abcdefghi-abcdefghi-abcdefghi-ab"),
        ("~/src/" + "a" * 31 + "_x", "a" * 31),
    ],
)
def test_the_id_comes_from_the_folders_name(path: str, expected: str) -> None:
    """Lowercase, each run of other characters one hyphen, starting with a letter, at most 32
    characters with no hyphen at the end; repo when nothing's left."""
    assert id_for(path) == expected


@pytest.mark.parametrize(
    "text",
    [
        HEAD + "repos:\n  - id: x\n    path: ~/x\npaths:\n  checkout: ~/code/acme\n" + AGENTS,
        HEAD + "paths:\n  state: ~/state\n" + AGENTS,
        HEAD + "paths: ~/code/acme\n" + AGENTS,
        HEAD + AGENTS,
    ],
    ids=["repos already there", "no checkout", "paths not a section", "no paths"],
)
def test_a_file_this_step_cant_read_is_left_as_it_is(tmp_path: Path, text: str) -> None:
    """Nothing the user wrote is overwritten: migrate's own check then names what's wrong."""
    assert migrated(tmp_path, text) == text.replace("version: 1", "version: 2")


needs_examples = pytest.mark.skipif(not EXAMPLES.is_dir(), reason="examples/ isn't here")


def repos_block(text: str) -> tuple[str, str, str]:
    """`text` as the part before repos, the repos block, and the part after it."""
    start = text.index("\nrepos:\n") + 1
    end = start + len("repos:\n")
    lines = text[end:].splitlines(keepends=True)
    for line in lines:
        if not line.startswith((" ", "\n")):
            break
        end += len(line)
    return text[:start], text[start:end], text[end:]


@needs_examples
@pytest.mark.parametrize("name", NAMES)
def test_each_old_example_migrates_to_the_new_one(tmp_path: Path, name: str) -> None:
    """Outside repos, an old example migrates to exactly the new one. Inside, the migrated
    entry's comment and path are the new first entry's, unchanged: the rest of the repos block
    was added on purpose."""
    old = read(FIXTURES / f"example-{name}-v1.yaml")
    new = read(EXAMPLES / name / "horkos.yaml")
    before, block, after = repos_block(migrated(tmp_path, old))
    new_before, new_block, new_after = repos_block(new)
    assert (before, after) == (new_before, new_after)
    comment, path = block.splitlines()[2:4]
    assert comment.lstrip().startswith("# Where your clone of")
    assert path.lstrip().startswith("path: ")
    first = new_block.split("\n  - ")[1]
    assert f"{comment}\n{path}\n" in "  - " + first


def test_migrate_writes_version_2_with_a_backup(tmp_path: Path) -> None:
    """horkos config migrate --yes writes the v2 file, keeps the v1 file as a backup, and the
    result loads."""
    (tmp_path / "roles").mkdir()
    (tmp_path / "roles" / "reviewer.md").write_text("You review.\n", encoding="utf-8")
    file = tmp_path / "horkos.yaml"
    file.write_text(read(FIXTURES / "commented-v1.yaml"), encoding="utf-8", newline="")
    result = runner.invoke(app, ["config", "migrate", "--yes", "--config", str(file)])
    assert result.exit_code == 0, result.output
    assert "Move paths.checkout into repos" in result.output
    assert read(file) == read(FIXTURES / "commented-v2.yaml")
    assert read(tmp_path / "horkos.yaml.v1.bak") == read(FIXTURES / "commented-v1.yaml")
    loaded = load_config(file, environ={})
    assert [(each.id, each.path) for each in loaded.config.repos] == [
        ("acme-shop", "~/code/Acme Shop")
    ]


def test_migrate_check_says_a_v1_file_needs_it(tmp_path: Path) -> None:
    """--check exits 1 on a version 1 file and writes nothing."""
    (tmp_path / "roles").mkdir()
    (tmp_path / "roles" / "reviewer.md").write_text("You review.\n", encoding="utf-8")
    file = tmp_path / "horkos.yaml"
    text = read(FIXTURES / "commented-v1.yaml")
    file.write_text(text, encoding="utf-8", newline="")
    result = runner.invoke(app, ["config", "migrate", "--check", "--config", str(file)])
    assert result.exit_code == 1, result.output
    assert read(file) == text


def test_a_v2_file_loads(tmp_path: Path) -> None:
    """The migrated fixture is a valid version 2 file."""
    (tmp_path / "roles").mkdir()
    (tmp_path / "roles" / "reviewer.md").write_text("You review.\n", encoding="utf-8")
    file = tmp_path / "horkos.yaml"
    file.write_text(read(FIXTURES / "commented-v2.yaml"), encoding="utf-8", newline="")
    assert load_config(file, environ={}).config.paths.state == "~/horkos-state/acme"


def test_a_v1_file_is_refused_with_the_fix(tmp_path: Path) -> None:
    """load_config never reads a version 1 file: it says to run horkos config migrate."""
    file = tmp_path / "horkos.yaml"
    file.write_text(read(FIXTURES / "commented-v1.yaml"), encoding="utf-8", newline="")
    with pytest.raises(ConfigLoadError) as caught:
        load_config(file, environ={})
    [problem] = caught.value.problems
    assert problem.message == "horkos.yaml is version 1; this Horkos reads version 2."
    assert problem.fix == "Run horkos config migrate to update it."
