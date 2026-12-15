"""One way to write config: only the config writer and horkos config migrate write horkos.yaml
and role files, through replace_file. See "Changing config from code" in CONTRIBUTING.md.

Python can't say which file a call writes, so the second test holds every module under
server/src to writing no file at all, except the few listed with what they write.
"""

import ast
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parents[2]
SOURCE = SERVER / "src"
CONFIG = SOURCE / "horkos" / "config"

MAY_CALL_REPLACE_FILE = {
    CONFIG / "document": "it defines replace_file",
    CONFIG / "__init__.py": "it exports the package's API",
    CONFIG / "writer": "the config writer",
    CONFIG / "commands" / "migrate.py": "horkos config migrate, which keeps a backup",
}
WRITES_OTHER_FILES = {
    CONFIG / "document" / "write.py": "replace_file itself",
    CONFIG / "commands" / "schema.py": "the JSON Schema and the reference page, for --output",
    SOURCE / "horkos" / "ledger": "the ledger, through SQLite, and horkos ledger export --output",
    SOURCE / "horkos" / "sample": "the sample repo it builds, and horkos sample manifest --output",
    SOURCE / "horkos" / "state": "server.lock and server.json, in the state folder",
    SOURCE / "horkos" / "access" / "token_file.py": "the access token, in the state folder",
    SOURCE / "horkos" / "logs" / "files.py": "the log files, in the state folder's logs folder",
    SOURCE / "horkos" / "errors" / "docs.py": "the generated errors and log events pages in docs/",
    SOURCE / "horkos" / "durable.py": "new owner-only files and os.replace, for backups and files",
    SOURCE / "horkos" / "files": "stored files, in the state folder's files folder",
    SOURCE / "horkos" / "backups": "backup files, a restore's staging and journal, and show's "
    "config snapshot, which is written only into an empty folder, never over horkos.yaml",
}
WRITE_METHODS = {"write_text", "write_bytes", "touch", "rename", "symlink_to", "hardlink_to"}
WRITE_FUNCTIONS = {
    "os": {"open", "replace", "rename", "renames", "link", "symlink", "truncate"},
    "shutil": {"copy", "copy2", "copyfile", "copyfileobj", "copytree", "move"},
    # An unnamed TemporaryFile has no path, so it can't be a config file.
    "tempfile": {"mkstemp", "NamedTemporaryFile"},
}
SOURCES = sorted(SOURCE.rglob("*.py"))


def allowed(path: Path, listed: dict[Path, str]) -> bool:
    return any(path == each or each in path.parents for each in listed)


def name(path: Path) -> str:
    return path.relative_to(SERVER).as_posix()


def uses_replace_file(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and any(a.name == "replace_file" for a in node.names):
            return True
        if isinstance(node, ast.Attribute) and node.attr == "replace_file":
            return True
    return False


def writes_a_file(call: ast.Call) -> bool:
    """Whether `call` opens a file for writing, writes one, or moves one into place."""
    function = call.func
    if isinstance(function, ast.Name) and function.id == "open":
        return _writing_mode(call, 1)
    if not isinstance(function, ast.Attribute):
        return False
    if isinstance(function.value, ast.Name) and function.value.id in WRITE_FUNCTIONS:
        return function.attr in WRITE_FUNCTIONS[function.value.id]
    if function.attr == "open":  # Path.open(mode)
        return _writing_mode(call, 0)
    return function.attr in WRITE_METHODS


def _writing_mode(call: ast.Call, position: int) -> bool:
    modes = [kw.value for kw in call.keywords if kw.arg == "mode"]
    if len(call.args) > position:
        modes.append(call.args[position])
    return any(
        not isinstance(mode, ast.Constant) or any(flag in str(mode.value) for flag in "wax+")
        for mode in modes
    )


@pytest.mark.parametrize("path", SOURCES, ids=name)
def test_only_the_writer_and_migrate_call_replace_file(path: Path) -> None:
    if allowed(path, MAY_CALL_REPLACE_FILE):
        return
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert not uses_replace_file(tree), f"{name(path)} uses replace_file: use the config writer"


@pytest.mark.parametrize("path", SOURCES, ids=name)
def test_nothing_else_writes_files(path: Path) -> None:
    if allowed(path, WRITES_OTHER_FILES):
        return
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    lines = [call.lineno for call in calls if writes_a_file(call)]
    assert not lines, f"{name(path)} writes a file on lines {lines}: change config with the writer"


@pytest.mark.parametrize(
    ("code", "writes"),
    [
        ("open(path, 'w')", True),
        ("open(path, mode='a')", True),
        ("open(path, mode)", True),
        ("open(path)", False),
        ("path.open('r+b')", True),
        ("path.open()", False),
        ("path.write_text(text)", True),
        ("os.replace(a, b)", True),
        ("shutil.copy(a, b)", True),
        ("tempfile.mkstemp()", True),
        ("tempfile.TemporaryFile()", False),
        ("text.replace('a', 'b')", False),
        ("path.read_text()", False),
    ],
)
def test_the_check_sees_each_way_to_write(code: str, writes: bool) -> None:
    call = ast.parse(code, mode="eval").body
    assert isinstance(call, ast.Call)
    assert writes_a_file(call) is writes


def test_the_check_sees_replace_file() -> None:
    assert uses_replace_file(ast.parse("from horkos.config import replace_file"))
    assert uses_replace_file(ast.parse("horkos.config.replace_file(path, text)"))
    assert not uses_replace_file(ast.parse("from horkos.config import plan_change"))


def test_every_listed_path_is_there() -> None:
    for each in [*MAY_CALL_REPLACE_FILE, *WRITES_OTHER_FILES]:
        assert each.exists(), each
