"""Each edit by KeyPath, on a file full of comments: above a key, at the end of its line, and
inside a block. A key's own comments go with it; every other comment stays where it was."""

from collections.abc import Callable
from pathlib import Path

import pytest

from horkos.config import (
    ConfigDocument,
    EditError,
    KeyPath,
    delete_key,
    get_value,
    move_key,
    rename_key,
    set_value,
)

FILE = """\
# Acme's room.

version: 1  # The format of this file.
project:
  # The project's name.
  name: Acme  # As the room shows it.
  # Inside project, above slug.
  slug: acme
# About the engine.
engine:
  kind: claude-code
  # How sessions sign in.
  auth: api-key  # Never the key itself.

  # Where sessions run.
  runtime: docker  # Or host.
agents:
  - id: lead  # Leads.
    role: roles/lead.md
  # The builder.
  - id: builder
    role: roles/builder.md
# The end.
"""


def load(tmp_path: Path, text: str = FILE) -> ConfigDocument:
    (tmp_path / "horkos.yaml").write_text(text, encoding="utf-8", newline="")
    return ConfigDocument.load(tmp_path / "horkos.yaml")


def path(text: str) -> KeyPath:
    return KeyPath.parse(text)


def changed(document: ConfigDocument, old: str, new: str) -> str:
    """The file's text with `old` replaced by `new`, once: what an edit should give."""
    assert document.original.count(old) == 1, old
    return document.original.replace(old, new)


def test_get_reads_a_value_by_its_path(tmp_path: Path) -> None:
    document = load(tmp_path)
    assert get_value(document, path("engine.auth")) == "api-key"
    assert get_value(document, path("agents[1].id")) == "builder"
    assert get_value(document, path("project")) == {"name": "Acme", "slug": "acme"}


def test_set_keeps_the_comments_on_and_around_the_key(tmp_path: Path) -> None:
    document = load(tmp_path)
    set_value(document, path("engine.auth"), "subscription")
    set_value(document, path("agents[0].id"), "chief")
    expected = changed(document, "auth: api-key  #", "auth: subscription  #")
    assert document.text() == expected.replace("id: lead  #", "id: chief  #")


def test_set_keeps_the_quotes_text_was_written_with(tmp_path: Path) -> None:
    document = load(tmp_path, "version: 1\nname: 'Acme'\n")
    set_value(document, path("name"), "Acme Labs")
    assert document.text() == "version: 1\nname: 'Acme Labs'\n"


def test_text_that_reads_as_a_number_keeps_the_comment_after_it_as_far(tmp_path: Path) -> None:
    document = load(tmp_path, "version: 1\nport: 8787  # The default.\n")
    set_value(document, path("port"), "8800")
    assert document.text() == "version: 1\nport: '8800'  # The default.\n"


def test_set_adds_a_missing_key_at_the_end_of_its_mapping(tmp_path: Path) -> None:
    document = load(tmp_path)
    set_value(document, path("engine.model"), "opus")
    # The comment above agents stays above agents, after the new key.
    assert document.text() == changed(
        document,
        "  runtime: docker  # Or host.\n",
        "  runtime: docker  # Or host.\n  model: opus\n",
    )


def test_set_one_past_the_end_of_a_list_adds_an_item(tmp_path: Path) -> None:
    document = load(tmp_path)
    set_value(document, path("agents[2]"), {"id": "tester", "role": "roles/tester.md"})
    # The comment below the list stays below it, after the new item.
    assert document.text() == changed(
        document,
        "    role: roles/builder.md\n",
        "    role: roles/builder.md\n  - id: tester\n    role: roles/tester.md\n",
    )


def test_an_added_item_goes_above_a_blank_line_and_the_next_sections_lead(
    tmp_path: Path,
) -> None:
    text = "version: 1\nmounts:\n  - /code  # Read-write.\n\n# Next.\nb: 2\n"
    document = load(tmp_path, text)
    set_value(document, path("mounts[1]"), "/cache")
    assert document.text() == changed(document, "# Read-write.\n", "# Read-write.\n  - /cache\n")


def test_set_replaces_a_section_and_keeps_the_lines_after_it(tmp_path: Path) -> None:
    document = load(tmp_path)
    set_value(document, path("project"), {"name": "Acme Labs"})
    old = "project:\n  # The project's name.\n  name: Acme  # As the room shows it.\n"
    old += "  # Inside project, above slug.\n  slug: acme\n"
    assert document.text() == changed(document, old, "project:\n  name: Acme Labs\n")


def test_set_replaces_a_section_with_one_value(tmp_path: Path) -> None:
    document = load(
        tmp_path, "version: 1  # Kept.\nserver:  # The server.\n  port: 1\n# Next.\nb: 2\n"
    )
    set_value(document, path("server"), 8800)
    assert document.text() == "version: 1  # Kept.\nserver: 8800  # The server.\n# Next.\nb: 2\n"


def test_set_replaces_one_value_with_a_section(tmp_path: Path) -> None:
    document = load(tmp_path, "version: 1\nserver: 8800  # The server.\n# Next.\nb: 2\n")
    set_value(document, path("server"), {"port": 8800})
    assert document.text() == "version: 1\nserver:  # The server.\n  port: 8800\n# Next.\nb: 2\n"


def test_rename_keeps_the_key_in_place_with_its_comments(tmp_path: Path) -> None:
    document = load(tmp_path)
    rename_key(document, path("engine.auth"), "sign_in")
    # The comment at the end of the line keeps its distance from the value.
    assert document.text() == changed(
        document, "  auth: api-key  # Never", "  sign_in: api-key  # Never"
    )


def test_rename_a_section(tmp_path: Path) -> None:
    document = load(tmp_path)
    rename_key(document, path("project"), "team")
    assert document.text() == changed(document, "\nproject:\n", "\nteam:\n")


def test_delete_takes_the_key_and_its_own_comments_only(tmp_path: Path) -> None:
    document = load(tmp_path)
    delete_key(document, path("engine.auth"))
    # The blank line and the comment above runtime stay.
    assert document.text() == changed(
        document, "  # How sessions sign in.\n  auth: api-key  # Never the key itself.\n", ""
    )


def test_delete_the_last_key_keeps_the_comment_above_the_next_section(tmp_path: Path) -> None:
    document = load(tmp_path)
    delete_key(document, path("project.slug"))
    assert document.text() == changed(
        document, "  # Inside project, above slug.\n  slug: acme\n", ""
    )


def test_delete_the_first_key_of_a_section(tmp_path: Path) -> None:
    document = load(tmp_path)
    delete_key(document, path("project.name"))
    assert document.text() == changed(
        document, "  # The project's name.\n  name: Acme  # As the room shows it.\n", ""
    )


def test_delete_a_whole_section_and_a_list_item(tmp_path: Path) -> None:
    document = load(tmp_path)
    delete_key(document, path("engine"))
    delete_key(document, path("agents[0]"))
    expected = changed(document, document.original[document.original.index("# About") :], "")
    expected += (
        "agents:\n  # The builder.\n  - id: builder\n    role: roles/builder.md\n# The end.\n"
    )
    assert document.text() == expected


def test_move_appends_with_the_comments_and_indents_them_again(tmp_path: Path) -> None:
    document = load(tmp_path)
    move_key(document, path("engine.auth"), path("project"))
    expected = changed(
        document, "  # How sessions sign in.\n  auth: api-key  # Never the key itself.\n", ""
    )
    expected = expected.replace(
        "  slug: acme\n",
        "  slug: acme\n  # How sessions sign in.\n  auth: api-key  # Never the key itself.\n",
    )
    assert document.text() == expected


def test_move_to_a_position_and_to_the_top(tmp_path: Path) -> None:
    document = load(tmp_path)
    move_key(document, path("engine.runtime"), path("engine"), 0)
    move_key(document, path("project.name"), KeyPath())
    text = document.text()
    assert (
        "engine:\n  # Where sessions run.\n  runtime: docker  # Or host.\n  kind: claude-code\n"
        in (text)
    )
    assert "# The builder.\n  - id: builder\n    role: roles/builder.md\n" in text
    assert text.endswith(
        "    role: roles/builder.md\n# The project's name.\nname: Acme  # As the room shows it.\n"
        "# The end.\n"
    )
    assert "project:\n  # Inside project, above slug.\n  slug: acme\n" in text


def test_move_into_a_section_an_edit_made(tmp_path: Path) -> None:
    document = load(tmp_path, "version: 1\n# The port.\nport: 8800  # Not 8787.\n")
    set_value(document, path("server"), {})
    move_key(document, path("port"), path("server"))
    assert document.text() == "version: 1\nserver:\n  # The port.\n  port: 8800  # Not 8787.\n"


def test_move_refuses_a_key_the_target_has(tmp_path: Path) -> None:
    document = load(tmp_path, "version: 1\na:\n  x: 1\nb:\n  x: 2\n")
    with pytest.raises(EditError, match=r"^horkos.yaml already has b.x.$"):
        move_key(document, path("a.x"), path("b"))


def test_an_edited_document_loads_the_same_as_it_dumps(tmp_path: Path) -> None:
    document = load(tmp_path)
    move_key(document, path("engine.auth"), path("project"))
    rename_key(document, path("project.auth"), "sign_in")
    assert load(tmp_path, document.text()).text() == document.text()


type Edit = Callable[[ConfigDocument], object]

CLEAR_ERRORS: list[tuple[Edit, str]] = [
    (lambda d: get_value(d, path("engine.model")), "horkos.yaml has no engine.model."),
    (lambda d: get_value(d, path("agents[2]")), "horkos.yaml has no agents[2]."),
    (lambda d: get_value(d, path("version.x")), "horkos.yaml has no version.x."),
    (lambda d: get_value(d, KeyPath()), "An edit needs a key path, such as server.port."),
    (lambda d: set_value(d, path("server.port"), 1), "horkos.yaml has no server.port."),
    (lambda d: set_value(d, path("agents[3]"), {}), "horkos.yaml has no agents[3]."),
    (lambda d: delete_key(d, path("engine.model")), "horkos.yaml has no engine.model."),
    (
        lambda d: rename_key(d, path("engine.auth"), "kind"),
        "horkos.yaml already has engine.kind.",
    ),
    (
        lambda d: rename_key(d, path("agents[0]"), "x"),
        "agents[0] is an item of a list: only a key can be renamed.",
    ),
    (lambda d: move_key(d, path("engine"), path("engine")), "engine can't move into itself."),
    (
        lambda d: move_key(d, path("engine.auth"), path("version")),
        "version isn't a section, so it can't hold auth.",
    ),
    (
        lambda d: move_key(d, path("engine.auth"), path("project"), 3),
        "auth can go at 0 to 2 in project, not 3.",
    ),
    (
        lambda d: move_key(d, path("agents[0]"), path("project")),
        "agents[0] is an item of a list: only a key can be moved.",
    ),
]


@pytest.mark.parametrize(("edit", "message"), CLEAR_ERRORS)
def test_a_missing_path_or_a_clash_is_a_clear_error(
    tmp_path: Path, edit: Edit, message: str
) -> None:
    document = load(tmp_path)
    with pytest.raises(EditError) as caught:
        edit(document)
    assert str(caught.value) == message
    assert document.text() == FILE


NESTED = """\
version: 1
engine:
  # The engine's sandbox.
  sandbox:  # Where it runs.
    # The image.
    image: acme  # Pinned.
    mounts:
      # The code.
      - /code  # Read-write.
      - /cache
  kind: claude-code
server:
  port: 8800
"""


def test_move_a_section_up_takes_its_inner_comments_with_it(tmp_path: Path) -> None:
    document = load(tmp_path, NESTED)
    move_key(document, path("engine.sandbox"), KeyPath())
    assert document.text() == (
        "version: 1\n"
        "engine:\n"
        "  kind: claude-code\n"
        "server:\n"
        "  port: 8800\n"
        "# The engine's sandbox.\n"
        "sandbox:  # Where it runs.\n"
        "  # The image.\n"
        "  image: acme  # Pinned.\n"
        "  mounts:\n"
        "    # The code.\n"
        "    - /code  # Read-write.\n"
        "    - /cache\n"
    )


def test_move_a_section_down_and_back_gives_the_same_file(tmp_path: Path) -> None:
    document = load(tmp_path, NESTED)
    move_key(document, path("engine.sandbox"), path("server"))
    assert "server:\n  port: 8800\n  # The engine's sandbox.\n  sandbox:  # Where it runs.\n" in (
        document.text()
    )
    assert "      - /code  # Read-write.\n" in document.text()
    move_key(document, path("server.sandbox"), path("engine"), 0)
    assert document.text() == NESTED


def test_set_writes_lists_and_sections_in_the_files_layout(tmp_path: Path) -> None:
    document = load(tmp_path, NESTED)
    set_value(document, path("server.hosts"), ["::1", {"name": "acme"}])
    set_value(document, path("engine.sandbox.mounts"), ("/code",))
    text = document.text()
    assert text.endswith("  port: 8800\n  hosts:\n    - ::1\n    - name: acme\n")
    assert "    mounts:\n      - /code\n  kind: claude-code\n" in text


def test_a_comment_keeps_its_distance_from_a_quoted_value(tmp_path: Path) -> None:
    document = load(tmp_path, "version: 1\nname: 'Acme'  # Shown.\nport: 8800  # Not 8787.\n")
    set_value(document, path("name"), "Acme Labs")
    set_value(document, path("port"), None)
    assert document.text() == "version: 1\nname: 'Acme Labs'  # Shown.\nport:  # Not 8787.\n"


def test_delete_a_list_item_moves_the_later_comments_up(tmp_path: Path) -> None:
    document = load(tmp_path, NESTED)
    delete_key(document, path("engine.sandbox.mounts[0]"))
    assert "    mounts:\n      - /cache\n  kind: claude-code\n" in document.text()


def test_move_to_the_start_of_a_section_with_a_comment_on_its_line(tmp_path: Path) -> None:
    document = load(tmp_path, NESTED)
    move_key(document, path("engine.kind"), path("engine.sandbox"), 0)
    assert "  sandbox:  # Where it runs.\n    kind: claude-code\n    # The image.\n" in (
        document.text()
    )


def test_list_items_keep_their_own_comments(tmp_path: Path) -> None:
    text = "version: 1\nhosts:\n  - a  # First.\n  - b  # Second.\n  - c  # Third.\n"
    document = load(tmp_path, text)
    delete_key(document, path("hosts[0]"))
    set_value(document, path("hosts[1]"), True)
    assert document.text() == "version: 1\nhosts:\n  - b  # Second.\n  - true  # Third.\n"


@pytest.mark.parametrize(
    ("text", "key", "after"),
    [
        (
            "version: 1\nproject:  # P.\n  # Its name.\n  name: Acme  # Shown.\n\nb: 2\n",
            "project.name",
            "version: 1\nproject: {}  # P.\n\nb: 2\n",
        ),
        (
            "version: 1\nproject:\n  name: Acme\n\nb: 2\n",
            "project.name",
            "version: 1\nproject: {}\n\nb: 2\n",
        ),
        (
            "version: 1\nm:  # M.\n  - /code  # C.\n# Next.\nb: 2\n",
            "m[0]",
            "version: 1\nm: []  # M.\n# Next.\nb: 2\n",
        ),
        (
            "version: 1\nproject:\n  # Its name.\n  name: Acme\nb: 2\n",
            "project.name",
            "version: 1\nproject: {}\nb: 2\n",
        ),
    ],
    ids=["a section with comments", "a section without", "a list", "a section with a lead"],
)
def test_delete_the_last_item_leaves_an_empty_value_on_the_keys_line(
    tmp_path: Path, text: str, key: str, after: str
) -> None:
    document = load(tmp_path, text)
    delete_key(document, path(key))
    assert document.text() == after
