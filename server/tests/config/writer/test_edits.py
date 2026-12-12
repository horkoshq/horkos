"""Each edit is checked when it's made, and comes back the same from its JSON form."""

import json
from typing import Any

import pytest

from horkos.config import (
    MAX_ROLE_FILE_BYTES,
    DeleteKey,
    Edit,
    EditError,
    KeyPath,
    MoveKey,
    RenameKey,
    SetValue,
    WriteRoleFile,
    edit_from_json,
)


def key(text: str) -> KeyPath:
    return KeyPath.parse(text)


EDITS: list[Edit] = [
    SetValue(key("server.port"), 8800),
    SetValue(key("models.default"), {"preset": "fast", "effort": None}),
    SetValue(key("agents[1]"), {"id": "api", "role": "roles/api.md", "coordinator": False}),
    SetValue(key("models.extra_models"), [{"name": "claude-new-1", "efforts": ["low", 1.5]}]),
    DeleteKey(key("server.port")),
    RenameKey(key("models.presets.careful"), "thorough"),
    MoveKey(key("server.port"), key("engine")),
    MoveKey(key("server"), KeyPath(), 0),
    WriteRoleFile("roles/api.md", "# API\r\n\r\nYou build the API.\r\n"),
]


@pytest.mark.parametrize("edit", EDITS, ids=lambda edit: edit.kind)
def test_every_edit_comes_back_from_its_json_form(edit: Edit) -> None:
    data = json.loads(json.dumps(edit.to_json()))
    assert data["kind"] == edit.kind
    assert edit_from_json(data) == edit


def test_the_json_form_is_plain() -> None:
    assert SetValue(key("agents[0].model"), "opus").to_json() == {
        "kind": "set_value",
        "key": "agents[0].model",
        "value": "opus",
    }
    assert MoveKey(key("server.port"), KeyPath()).to_json() == {
        "kind": "move_key",
        "key": "server.port",
        "new_parent": "",
        "position": None,
    }


def test_a_value_is_copied_so_the_edit_cant_change() -> None:
    value: dict[str, Any] = {"preset": "fast", "tags": ("a", "b")}
    edit = SetValue(key("models.default"), value)
    value["preset"] = "deep"
    assert edit.value == {"preset": "fast", "tags": ["a", "b"]}


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: SetValue(KeyPath(), 1), "An edit needs a key, such as server.port."),
        (lambda: DeleteKey(KeyPath()), "An edit needs a key, such as server.port."),
        (
            lambda: SetValue(key("version"), 2),
            "version changes only through horkos config migrate.",
        ),
        (lambda: DeleteKey(key("version")), "version changes only through horkos config migrate."),
        (
            lambda: RenameKey(key("project"), "version"),
            "version changes only through horkos config migrate.",
        ),
        (lambda: RenameKey(key("project"), ""), "Renaming project needs a new name."),
        (
            lambda: MoveKey(key("engine.version"), KeyPath()),
            "version changes only through horkos config migrate.",
        ),
        (
            lambda: MoveKey(key("server.port"), key("engine"), -1),
            "Moving server.port needs a position of 0 or more, or none.",
        ),
        (
            lambda: MoveKey(key("server.port"), key("engine"), True),  # pyright: ignore[reportArgumentType]
            "Moving server.port needs a position of 0 or more, or none.",
        ),
        (
            lambda: SetValue(key("server.port"), object()),  # pyright: ignore[reportArgumentType]
            "server.port can't be set to object: a value is text, a number, true or false, null, "
            "or a list or mapping of those, with text keys.",
        ),
        (
            lambda: SetValue(key("server.port"), float("inf")),
            "server.port can't be set to inf: a value is text, a number, true or false, null, "
            "or a list or mapping of those, with text keys.",
        ),
        (
            lambda: SetValue(key("models.presets"), {1: "fast"}),  # pyright: ignore[reportArgumentType]
            "models.presets can't be set to dict: a value is text, a number, true or false, "
            "null, or a list or mapping of those, with text keys.",
        ),
    ],
)
def test_an_edit_that_can_never_be_made_is_refused(make: Any, message: str) -> None:
    with pytest.raises(EditError) as caught:
        make()
    assert str(caught.value) == message


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("", "A role file needs a path, such as roles/reviewer.md."),
        (
            "/etc/passwd.md",
            "/etc/passwd.md isn't relative. Write it from the folder that holds "
            "horkos.yaml, such as roles/reviewer.md.",
        ),
        (
            "../outside.md",
            "../outside.md goes up a folder. Keep the file inside the folder that "
            "holds horkos.yaml, with no .. in its path.",
        ),
        (
            "roles\\api.md",
            "roles\\api.md uses backslashes. Use forward slashes, such as "
            "roles/reviewer.md, so the config works on every system.",
        ),
        ("roles/api.txt", "roles/api.txt isn't a Markdown file. A role file's name ends in .md."),
    ],
)
def test_a_role_file_outside_the_folder_or_not_markdown_is_refused(path: str, message: str) -> None:
    with pytest.raises(EditError) as caught:
        WriteRoleFile(path, "Text.\n")
    assert str(caught.value) == message


def test_role_file_text_is_utf8_of_at_most_256_kib() -> None:
    WriteRoleFile("roles/api.md", "x" * MAX_ROLE_FILE_BYTES)
    with pytest.raises(EditError) as caught:
        WriteRoleFile("roles/api.md", "x" * (MAX_ROLE_FILE_BYTES + 1))
    assert (
        str(caught.value)
        == "The text for roles/api.md is 257 KiB. A role file holds 256 KiB at most."
    )
    with pytest.raises(EditError) as caught:
        WriteRoleFile("roles/api.md", "\ud800")
    assert str(caught.value) == "The text for roles/api.md isn't valid UTF-8."


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], 'An edit is a JSON object, such as {"kind": "delete_key", ...}.'),
        (
            {"kind": "drop"},
            "An edit's kind is one of set_value, delete_key, rename_key, move_key, "
            "write_role_file, not 'drop'.",
        ),
        (
            {"kind": "set_value", "key": "server.port"},
            "This set_value edit needs value, as a value.",
        ),
        ({"kind": "delete_key", "key": 5}, "This delete_key edit needs key, as text."),
        (
            {"kind": "delete_key", "key": "Server"},
            "key: 'Server' isn't a key path, such as server.port or agents[1].id.",
        ),
        (
            {"kind": "write_role_file", "path": "roles/a.md"},
            "This write_role_file edit needs text, as text.",
        ),
    ],
)
def test_json_that_describes_no_edit_is_refused(data: object, message: str) -> None:
    with pytest.raises(EditError) as caught:
        edit_from_json(data)
    assert str(caught.value) == message
