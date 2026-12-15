"""config_facts(): each key's facts, read back from the schema."""

import pytest

from horkos.config import KeyFacts, KeyPath, config_facts, facts_pattern, find_facts, value_text


def facts(path: str) -> KeyFacts:
    found = find_facts(path)
    assert found is not None, path
    return found


def test_every_key_in_order() -> None:
    assert [each.path for each in config_facts()] == [
        "version",
        "project",
        "project.name",
        "operator",
        "operator.name",
        "operator.handle",
        "repos",
        "repos[].id",
        "repos[].path",
        "repos[].github",
        "repos[].remote",
        "repos[].push_branch",
        "repos[].review",
        "paths",
        "paths.state",
        "server",
        "server.host",
        "server.port",
        "server.socket",
        "server.tls",
        "server.tls.cert",
        "server.tls.key",
        "server.allowed_hosts",
        "server.allowed_origins",
        "server.trusted_proxies",
        "server.trust_socket_proxy",
        "server.max_request_bytes",
        "server.shutdown_timeout",
        "server.session_idle_hours",
        "logging",
        "logging.level",
        "logging.console_level",
        "logging.levels",
        "logging.file",
        "logging.max_file_mb",
        "logging.max_total_mb",
        "logging.keep_days",
        "backups",
        "backups.destination",
        "backups.encrypt_to",
        "backups.automatic",
        "backups.automatic.enabled",
        "backups.automatic.every",
        "backups.automatic.at",
        "backups.automatic.folder",
        "backups.automatic.keep_last",
        "backups.automatic.keep_days",
        "backups.automatic.encrypt",
        "backups.automatic.with_logs",
        "rooms",
        "rooms.id_prefix",
        "rooms.default_title",
        "rooms.title_max_chars",
        "rooms.reason_max_chars",
        "rooms.max_active",
        "rooms.start_with_one",
        "rooms.reason_required",
        "threads",
        "threads.main_title",
        "threads.title_max_chars",
        "threads.id_max_chars",
        "threads.max_open",
        "threads.tags",
        "threads.max_tags",
        "threads.reason_max_chars",
        "threads.reason_required",
        "messages",
        "messages.id_prefix",
        "messages.max_chars",
        "messages.max_files",
        "files",
        "files.max_bytes",
        "files.kinds",
        "files.name_max_chars",
        "files.room_quota_bytes",
        "files.id_prefix",
        "agents",
        "agents[].id",
        "agents[].name",
        "agents[].role",
        "agents[].coordinator",
        "agents[].preset",
        "agents[].model",
        "agents[].effort",
        "engine",
        "engine.kind",
        "engine.auth",
        "engine.runtime",
        "engine.script",
        "engine.time_scale",
        "engine.effort_cap",
        "models",
        "models.default",
        "models.default.preset",
        "models.default.model",
        "models.default.effort",
        "models.presets",
        "models.presets.<name>.model",
        "models.presets.<name>.effort",
        "models.roles",
        "models.roles.<name>.preset",
        "models.roles.<name>.model",
        "models.roles.<name>.effort",
        "models.extra_models",
        "models.extra_models[].name",
        "models.extra_models[].efforts",
    ]


def test_a_number_with_a_range_and_a_variable() -> None:
    port = facts("server.port")
    assert (
        port.description
        == "The port the server listens on, from 1 to 65535, or 0 to pick a free one."
    )
    assert (port.type, port.limits, port.default, port.example) == (
        "whole number",
        ("0 to 65535",),
        8787,
        8787,
    )
    assert port.environment == "HORKOS_SERVER__PORT"
    assert (port.required, port.has_default, port.holds_keys) == (False, True, False)


def test_a_key_in_a_list_has_no_variable_and_keeps_the_lists_rules() -> None:
    agent_id = facts("agents[2].id")
    assert agent_id.path == "agents[].id"
    assert agent_id.environment is None
    assert agent_id.rules == (
        "Can't be operator, all, everyone or room.",
        "Use lowercase letters, digits and single hyphens, starting with a letter.",
    )
    assert agent_id.limits == ("1 to 32 characters",)


def test_a_list_and_a_section() -> None:
    agents, server = facts("agents"), facts("server")
    assert (agents.type, agents.limits) == ("list", ("at least 1 item",))
    assert agents.rules == ("At most 1 can have coordinator: true.",)
    assert (agents.required, agents.holds_keys, agents.is_top) == (True, True, True)
    assert (server.type, server.required, server.environment) == ("section", False, None)


def test_engine_keys_say_which_kind_they_belong_to() -> None:
    kind, auth = facts("engine.kind"), facts("engine.auth")
    assert kind.allowed == ("claude-code", "fake", "managed-agents")
    assert (kind.default, kind.only_when, kind.environment) == (
        "claude-code",
        "",
        "HORKOS_ENGINE__KIND",
    )
    assert auth.only_when == "kind is claude-code"
    assert auth.allowed == ("subscription", "api-key")


def test_a_nullable_key_and_a_key_with_no_fixed_default() -> None:
    state, name = facts("paths.state"), facts("agents[].name")
    assert (state.type, state.limits, state.has_default, state.default) == (
        "text or null",
        ("not empty",),
        True,
        None,
    )
    assert (name.required, name.has_default) == (False, False)


def test_sections_by_name_have_their_names_rule_and_no_variable() -> None:
    presets = facts("models.presets")
    assert (presets.type, presets.holds_keys, presets.environment) == (
        "sections by name",
        True,
        None,
    )
    assert presets.rules == (
        "Names: Use lowercase letters, digits and single hyphens, starting with a letter.",
    )
    model = facts("models.presets.careful.model")
    assert (model.path, model.required, model.environment) == (
        "models.presets.<name>.model",
        True,
        None,
    )


def test_a_model_name_suggests_the_known_models_and_keeps_its_limits() -> None:
    model = facts("models.default.model")
    assert (model.type, model.limits, model.rules, model.allowed) == (
        "text or null",
        ("1 to 100 characters",),
        ("No spaces.",),
        (),
    )
    assert model.environment == "HORKOS_MODELS__DEFAULT__MODEL"


def test_find_facts_knows_no_other_key() -> None:
    assert find_facts("server.prot") is None


@pytest.mark.parametrize(
    ("path", "pattern"),
    [
        ("agents[1].role", "agents[].role"),
        ("server.port", "server.port"),
        ("agents", "agents"),
        ("models.presets.careful", "models.presets.<name>"),
        ("models.roles.api-2.effort", "models.roles.<name>.effort"),
        ("models.extra_models[0].efforts[1]", "models.extra_models[].efforts[]"),
    ],
)
def test_facts_pattern(path: str, pattern: str) -> None:
    assert facts_pattern(path) == pattern
    assert facts_pattern(KeyPath.parse(path)) == pattern


@pytest.mark.parametrize(
    ("value", "text"),
    [(None, "null"), (True, "true"), (False, "false"), (8787, "8787"), ("~", "~")],
)
def test_value_text(value: object, text: str) -> None:
    assert value_text(value) == text
