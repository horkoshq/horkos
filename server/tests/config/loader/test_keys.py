from typing import Annotated

import pytest
from pydantic import BaseModel, Field

from horkos.config import KeyPath
from horkos.config.loader.keys import (
    ListOf,
    MapOf,
    config_keys,
    keys_of,
    lookup,
    required_sections,
    single_values,
)


def test_the_keys_are_read_from_the_models() -> None:
    assert config_keys() == {
        "version": None,
        "project": {"name": None},
        "operator": {"name": None, "handle": None},
        "repos": ListOf(
            {
                "id": None,
                "path": None,
                "github": None,
                "remote": None,
                "push_branch": None,
                "review": None,
            }
        ),
        "paths": {"state": None},
        "server": {
            "host": None,
            "port": None,
            "socket": None,
            "tls": {"cert": None, "key": None},
            "allowed_hosts": ListOf(None),
            "allowed_origins": ListOf(None),
            "trusted_proxies": ListOf(None),
            "trust_socket_proxy": None,
            "max_request_bytes": None,
            "shutdown_timeout": None,
            "session_idle_hours": None,
        },
        "logging": {
            "level": None,
            "console_level": None,
            "levels": MapOf(None),
            "file": None,
            "max_file_mb": None,
            "max_total_mb": None,
            "keep_days": None,
        },
        "backups": {
            "destination": None,
            "encrypt_to": ListOf(None),
            "automatic": {
                "enabled": None,
                "every": None,
                "at": None,
                "folder": None,
                "keep_last": None,
                "keep_days": None,
                "encrypt": None,
                "with_logs": None,
            },
        },
        "rooms": {
            "id_prefix": None,
            "default_title": None,
            "title_max_chars": None,
            "reason_max_chars": None,
            "max_active": None,
            "start_with_one": None,
            "reason_required": ListOf(None),
        },
        "threads": {
            "main_title": None,
            "title_max_chars": None,
            "id_max_chars": None,
            "max_open": None,
            "tags": ListOf(None),
            "max_tags": None,
            "reason_max_chars": None,
            "reason_required": ListOf(None),
        },
        "messages": {"id_prefix": None, "max_chars": None, "max_files": None},
        "files": {
            "max_bytes": None,
            "kinds": ListOf(None),
            "name_max_chars": None,
            "room_quota_bytes": None,
            "id_prefix": None,
        },
        "agents": ListOf(
            {
                "id": None,
                "name": None,
                "role": None,
                "coordinator": None,
                "preset": None,
                "model": None,
                "effort": None,
            }
        ),
        "engine": {
            "kind": None,
            "script": None,
            "time_scale": None,
            "effort_cap": None,
            "auth": None,
            "runtime": None,
        },
        "models": {
            "default": {"preset": None, "model": None, "effort": None},
            "presets": MapOf({"model": None, "effort": None}),
            "roles": MapOf({"preset": None, "model": None, "effort": None}),
            "extra_models": ListOf({"name": None, "efforts": ListOf(None)}),
        },
    }


def test_the_required_sections_are_the_models_required_fields() -> None:
    assert required_sections() == ["project", "operator", "repos", "agents"]


def test_lookup_follows_keys_and_list_items() -> None:
    keys = config_keys()
    assert lookup(keys, KeyPath()) == keys
    assert lookup(keys, KeyPath.parse("server.port")) is None
    assert lookup(keys, KeyPath.parse("agents")) == keys["agents"]
    assert lookup(keys, KeyPath.parse("agents[3]")) == {
        "id": None,
        "name": None,
        "role": None,
        "coordinator": None,
        "preset": None,
        "model": None,
        "effort": None,
    }


@pytest.mark.parametrize("path", ["server.prot", "agents.id", "server[0]", "server.port.x"])
def test_lookup_refuses_a_path_with_no_key(path: str) -> None:
    with pytest.raises(KeyError):
        lookup(config_keys(), KeyPath.parse(path))


def test_single_values_leave_lists_out() -> None:
    assert [str(path) for path in single_values(config_keys())] == [
        "project.name",
        "operator.name",
        "operator.handle",
        "paths.state",
        "server.host",
        "server.port",
        "server.socket",
        "server.tls.cert",
        "server.tls.key",
        "server.trust_socket_proxy",
        "server.max_request_bytes",
        "server.shutdown_timeout",
        "server.session_idle_hours",
        "logging.level",
        "logging.console_level",
        "logging.file",
        "logging.max_file_mb",
        "logging.max_total_mb",
        "logging.keep_days",
        "backups.destination",
        "backups.automatic.enabled",
        "backups.automatic.every",
        "backups.automatic.at",
        "backups.automatic.folder",
        "backups.automatic.keep_last",
        "backups.automatic.keep_days",
        "backups.automatic.encrypt",
        "backups.automatic.with_logs",
        "rooms.id_prefix",
        "rooms.default_title",
        "rooms.title_max_chars",
        "rooms.reason_max_chars",
        "rooms.max_active",
        "rooms.start_with_one",
        "threads.main_title",
        "threads.title_max_chars",
        "threads.id_max_chars",
        "threads.max_open",
        "threads.max_tags",
        "threads.reason_max_chars",
        "messages.id_prefix",
        "messages.max_chars",
        "messages.max_files",
        "files.max_bytes",
        "files.name_max_chars",
        "files.room_quota_bytes",
        "files.id_prefix",
        "engine.kind",
        "engine.script",
        "engine.time_scale",
        "engine.effort_cap",
        "engine.auth",
        "engine.runtime",
        "models.default.preset",
        "models.default.model",
        "models.default.effort",
    ]


class Rule(BaseModel):
    paths: tuple[str, ...]


class Review(BaseModel):
    rules: tuple[Annotated[Rule, Field(description="A rule.")], ...]
    owner: Rule | None


def test_keys_are_found_through_annotated_and_optional_types() -> None:
    assert keys_of(Review) == {
        "rules": ListOf({"paths": ListOf(None)}),
        "owner": {"paths": ListOf(None)},
    }
