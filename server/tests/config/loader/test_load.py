"""load_config end to end: layers, sources, and the problems a user sees."""

import os
from pathlib import Path
from typing import cast

import pytest

from horkos.config import ConfigLoadError, KeyPath, Source, load_config
from tests.config.loader.files import MINIMAL, SHOWN, load, problems, write

PORT = MINIMAL + "server:\n  port: 8800\n"


def test_the_minimal_config_loads(tmp_path: Path) -> None:
    loaded = load(tmp_path)
    assert loaded.config.project.name == "Acme"
    assert loaded.config.repos[0].path == "~/code/acme"  # Stored as written.
    assert loaded.file == tmp_path / "horkos.yaml"
    assert loaded.folder == tmp_path
    assert loaded.file.is_absolute()


def test_server_port_from_each_layer(tmp_path: Path) -> None:
    environ = {"HORKOS_SERVER__PORT": "9000"}
    flags = {"server.port": (9100, "--port")}
    assert load(tmp_path).source_of("server.port") == Source.default()
    assert load(tmp_path, PORT).source_of("server.port") == Source.file(SHOWN, 14, 3)
    by_environment = load(tmp_path, PORT, environ=environ)
    assert by_environment.config.server.port == 9000
    assert by_environment.source_of("server.port") == Source.environment("HORKOS_SERVER__PORT")
    by_flag = load(tmp_path, PORT, environ=environ, flags=flags)
    assert by_flag.config.server.port == 9100
    assert by_flag.source_of("server.port") == Source.flag("--port")
    assert by_flag.source_of("server.host") == Source.default()


def test_every_key_path_has_a_source(tmp_path: Path) -> None:
    text = MINIMAL + "  - id: lead\n    role: roles/reviewer.md\n    coordinator: true\n"
    loaded = load(tmp_path, text, environ={"HORKOS_ENGINE__AUTH": "api-key"})
    paths: list[KeyPath] = []

    def walk(value: object, path: KeyPath) -> None:
        if path.parts:
            paths.append(path)
        if isinstance(value, dict):
            for key, inner in cast(dict[str, object], value).items():
                walk(inner, path.child(key))
        elif isinstance(value, tuple | list):
            for index, inner in enumerate(cast(list[object], value)):
                walk(inner, path.child(index))

    walk(loaded.config.model_dump(), KeyPath())
    assert set(loaded.sources) == set(paths)
    assert {str(path): str(loaded.source_of(path)) for path in paths} == {
        "version": "horkos.yaml:1:1",
        "project": "horkos.yaml:2:1",
        "project.name": "horkos.yaml:3:3",
        "operator": "horkos.yaml:4:1",
        "operator.name": "horkos.yaml:5:3",
        "operator.handle": "horkos.yaml:6:3",
        "repos": "horkos.yaml:7:1",
        "repos[0]": "horkos.yaml:8:5",
        "repos[0].id": "horkos.yaml:8:5",
        "repos[0].path": "horkos.yaml:9:5",
        "repos[0].github": "default",
        "repos[0].remote": "default",
        "repos[0].push_branch": "default",
        "repos[0].review": "default",
        "paths": "default",
        "paths.state": "default",
        "server": "default",
        "server.host": "default",
        "server.port": "default",
        "server.socket": "default",
        "server.tls": "default",
        "server.tls.cert": "default",
        "server.tls.key": "default",
        "server.allowed_hosts": "default",
        "server.allowed_origins": "default",
        "server.trusted_proxies": "default",
        "server.trust_socket_proxy": "default",
        "server.max_request_bytes": "default",
        "server.shutdown_timeout": "default",
        "server.session_idle_hours": "default",
        "logging": "default",
        "logging.level": "default",
        "logging.console_level": "default",
        "logging.levels": "default",
        "logging.file": "default",
        "logging.max_file_mb": "default",
        "logging.max_total_mb": "default",
        "logging.keep_days": "default",
        "backups": "default",
        "backups.destination": "default",
        "backups.encrypt_to": "default",
        "backups.automatic": "default",
        "backups.automatic.enabled": "default",
        "backups.automatic.every": "default",
        "backups.automatic.at": "default",
        "backups.automatic.folder": "default",
        "backups.automatic.keep_last": "default",
        "backups.automatic.keep_days": "default",
        "backups.automatic.encrypt": "default",
        "backups.automatic.with_logs": "default",
        "rooms": "default",
        "rooms.id_prefix": "default",
        "rooms.default_title": "default",
        "rooms.title_max_chars": "default",
        "rooms.reason_max_chars": "default",
        "rooms.max_active": "default",
        "rooms.start_with_one": "default",
        "rooms.reason_required": "default",
        "rooms.reason_required[0]": "default",
        "threads": "default",
        "threads.main_title": "default",
        "threads.title_max_chars": "default",
        "threads.id_max_chars": "default",
        "threads.max_open": "default",
        "threads.tags": "default",
        "threads.max_tags": "default",
        "threads.reason_max_chars": "default",
        "threads.reason_required": "default",
        "messages": "default",
        "messages.id_prefix": "default",
        "messages.max_chars": "default",
        "messages.max_files": "default",
        "files": "default",
        "files.max_bytes": "default",
        "files.kinds": "default",
        "files.kinds[0]": "default",
        "files.kinds[1]": "default",
        "files.kinds[2]": "default",
        "files.name_max_chars": "default",
        "files.room_quota_bytes": "default",
        "files.id_prefix": "default",
        "agents": "horkos.yaml:10:1",
        "agents[0]": "horkos.yaml:11:5",
        "agents[0].id": "horkos.yaml:11:5",
        "agents[0].name": "default",
        "agents[0].role": "horkos.yaml:12:5",
        "agents[0].coordinator": "default",
        "agents[0].preset": "default",
        "agents[0].model": "default",
        "agents[0].effort": "default",
        "agents[1]": "horkos.yaml:13:5",
        "agents[1].id": "horkos.yaml:13:5",
        "agents[1].name": "default",
        "agents[1].role": "horkos.yaml:14:5",
        "agents[1].coordinator": "horkos.yaml:15:5",
        "agents[1].preset": "default",
        "agents[1].model": "default",
        "agents[1].effort": "default",
        "engine": "HORKOS_ENGINE__AUTH",
        "engine.kind": "default",
        "engine.auth": "HORKOS_ENGINE__AUTH",
        "engine.runtime": "default",
        "models": "default",
        "models.default": "default",
        "models.default.preset": "default",
        "models.default.model": "default",
        "models.default.effort": "default",
        "models.presets": "default",
        "models.roles": "default",
        "models.extra_models": "default",
    }


def test_source_of_refuses_a_path_the_config_doesnt_have(tmp_path: Path) -> None:
    loaded = load(tmp_path)
    with pytest.raises(KeyError, match="agents\\[5\\] isn't a key path in this config"):
        loaded.source_of("agents[5]")
    assert loaded.source_of(KeyPath.parse("agents[0].id")) == loaded.source_of("agents[0].id")


SAMPLES: dict[str, tuple[str, dict[str, str], str]] = {
    "syntax error": (
        MINIMAL + "server:\n  host: ::1\n port: 1\n",
        {},
        "horkos.yaml:15:2: This line is indented differently from the lines around it. "
        "Line it up with the other keys at its level, using spaces.",
    ),
    "duplicate key": (
        MINIMAL.replace("  handle: dana\n", "  handle: dana\n  name: Dana\n"),
        {},
        "horkos.yaml:7:3: operator.name: This key is set twice, on lines 5 and 7. "
        "Keep one of them.",
    ),
    "tag": (
        MINIMAL.replace("name: Acme", "name: !!python/object:os.system Acme"),
        {},
        "horkos.yaml:3:9: !!python/object:os.system is a YAML tag, and horkos.yaml can't use "
        "tags: it holds plain data only. Remove !!python/object:os.system. To keep a value as "
        "text, put it in quotes.",
    ),
    "unquoted 3.10": (
        MINIMAL.replace("name: Acme", "name: 3.10"),
        {},
        "horkos.yaml:3:9: project.name: Must be text, got the number 3.10. "
        "Put it in quotes: '3.10'.",
    ),
    "reserved agent id": (
        MINIMAL.replace("id: reviewer", "id: room"),
        {},
        "horkos.yaml:11:9: agents[0].id: Agent id room is reserved: it means the room itself. "
        "Choose another id.",
    ),
    "unknown key": (
        PORT.replace("port:", "prot:"),
        {},
        "horkos.yaml:14:3: server.prot: server has no key prot. "
        "Did you mean port? Rename it, or remove it.",
    ),
    "missing section": (
        MINIMAL.replace("repos:\n  - id: acme\n    path: ~/code/acme\n", ""),
        {},
        "horkos.yaml:1:1: repos: This section is required, but it's missing. "
        "Add repos: at the top level.",
    ),
    "bad environment override": (
        MINIMAL,
        {"HORKOS_SERVER__PORT": "eighty"},
        'HORKOS_SERVER__PORT: server.port: Must be a whole number, got the text "eighty".',
    ),
    "missing role file": (
        MINIMAL.replace("roles/reviewer.md", "roles/builder.md"),
        {},
        "horkos.yaml:12:11: agents[0].role: The role file roles/builder.md doesn't exist. "
        "It's read from {folder}. Create it, or correct the path.",
    ),
    "value out of range": (
        PORT.replace("8800", "70000"),
        {},
        "horkos.yaml:14:9: server.port: Must be at most 65535, got 70000.",
    ),
}


@pytest.mark.parametrize(("text", "environ", "expected"), SAMPLES.values(), ids=list(SAMPLES))
def test_sample_problems(tmp_path: Path, text: str, environ: dict[str, str], expected: str) -> None:
    found = problems(tmp_path, text, environ=environ)
    assert "\n".join(found) == expected.format(folder=tmp_path)


def test_problems_from_every_stage_come_together_in_file_order(tmp_path: Path) -> None:
    text = MINIMAL.replace("roles/reviewer.md", "roles/builder.md").replace("Acme", "3.10")
    assert [
        line.split(": ")[0] for line in problems(tmp_path, text, environ={"HORKOS_X__Y": "1"})
    ] == [
        "horkos.yaml:3:9",
        "horkos.yaml:12:11",
        "HORKOS_X__Y",
    ]


def test_a_syntax_error_stops_before_the_environment_and_validation(tmp_path: Path) -> None:
    found = problems(tmp_path, "project: {a: 1\n", environ={"HORKOS_X__Y": "1"})
    assert found == [
        "horkos.yaml:1:10: A mapping opened with { here isn't closed. "
        "Add } after its last key, with a comma between keys."
    ]


def test_a_file_found_above_the_current_folder_is_named_in_full(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL.replace("Acme", "3.10"))
    (tmp_path / "src").mkdir()
    with pytest.raises(ConfigLoadError) as caught:
        load_config(environ={}, cwd=tmp_path / "src")
    assert str(caught.value).startswith(f"{tmp_path / 'horkos.yaml'}:3:9: project.name: ")


def test_the_path_given_is_loaded(tmp_path: Path) -> None:
    write(tmp_path, MINIMAL)
    (tmp_path / "horkos.yaml").rename(tmp_path / "acme.yaml")
    loaded = load_config("acme.yaml", environ={}, cwd=tmp_path)
    assert loaded.file == tmp_path / "acme.yaml"


def test_the_real_environment_and_folder_are_the_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in [name for name in os.environ if name.upper().startswith("HORKOS_")]:
        monkeypatch.delenv(name)
    write(tmp_path, MINIMAL)
    monkeypatch.chdir(tmp_path)
    # Windows reads variable names in any case and gives them back in capitals.
    monkeypatch.setenv("horkos_server__port", "8800")
    loaded = load_config()
    assert loaded.config.server.port == 8800
    assert loaded.source_of("server.port").name.upper() == "HORKOS_SERVER__PORT"
    assert loaded.file == tmp_path / "horkos.yaml"


GLOBAL_READS = ("os.environ", "getenv", "cwd()", "getcwd", "home()", "expanduser")


@pytest.mark.parametrize(
    "path",
    sorted((Path(__file__).parents[3] / "src" / "horkos" / "config" / "loader").glob("*.py")),
    ids=lambda path: path.name,
)
def test_only_load_config_reads_the_environment_or_the_current_folder(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    found = {name for name in GLOBAL_READS if name in text}
    assert found == ({"os.environ", "cwd()"} if path.name == "load.py" else set())


def test_a_file_that_starts_with_the_editor_comment_loads(tmp_path: Path) -> None:
    modeline = "# yaml-language-server: $schema=https://horkoshq.github.io/horkos/schema/horkos.schema.json\n"
    loaded = load(tmp_path, modeline + MINIMAL)
    assert loaded.config.project.name == "Acme"
    assert loaded.source_of("project.name") == Source.file(SHOWN, 4, 3)
