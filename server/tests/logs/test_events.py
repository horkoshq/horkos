"""The event registry, the levels' meanings, and event() at each event's registered level."""

import ast
import inspect
import logging
import os
from pathlib import Path

import pytest

import horkos
from horkos.logs import EVENTS, LEVEL_MEANINGS, LEVELS, event
from horkos.logs import events as registry
from horkos.logs.emit import checked, event_logger
from tests.log_kit import Logs


def test_every_level_has_one_documented_meaning() -> None:
    assert LEVELS == ("debug", "info", "warning", "error", "critical")
    assert set(LEVEL_MEANINGS) == set(LEVELS)
    for level in LEVELS:
        assert LEVEL_MEANINGS[level].endswith(".")
        assert logging.getLevelNamesMapping()[level.upper()]  # A level logging knows.
    source = inspect.getsource(registry)
    assert "LEVEL_MEANINGS" in source.split('"""')[1]  # The module's docstring points at them.


def test_every_event_is_well_formed() -> None:
    assert len(EVENTS) >= 25
    for name, found in EVENTS.items():
        assert found.name == name
        assert found.level in (*LEVELS, None)
        assert found.area == "aiohttp" or found.area.startswith("horkos.")
        assert found.description.endswith(".")


def test_a_name_must_be_dotted_lowercase_and_new() -> None:
    with pytest.raises(ValueError, match="isn't a dotted lowercase event name"):
        registry.register("Server.Started", "info", "horkos.server", "No.")
    with pytest.raises(ValueError, match="registered already"):
        registry.register("server.listening", "info", "horkos.server", "Twice.")


def test_event_logs_at_its_level_under_its_area(logs: Logs) -> None:
    event("server.stopping_now", "Stopping now: a second stop request.", reason="Ctrl+C")
    line = logs.one("server.stopping_now")
    assert line["level"] == "warning"
    assert line["process"] == {"pid": os.getpid(), "logger": "horkos.server"}
    assert line["fields"] == {"reason": "Ctrl+C"}


def test_a_field_may_be_called_name(logs: Logs) -> None:
    event("secret.set", "Saved the secret acme-key for this project.", name="acme-key")
    assert logs.one("secret.set")["fields"] == {"name": "acme-key"}


def test_an_unregistered_event_raises_in_the_tests() -> None:
    with pytest.raises(ValueError, match="isn't registered"):
        event("server.made_up", "Nothing.")


def test_outside_the_tests_it_is_logged_after_a_warning(
    logs: Logs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("HORKOS_LOG_STRICT")
    assert checked("server.made_up") is None
    assert event_logger("server.made_up").name == "horkos"
    event("server.made_up", "A record from a bug.")
    warnings = logs.events("logs.unregistered_event")
    assert [line["fields"] for line in warnings] == [{"name": "server.made_up"}] * 3
    assert logs.one("server.made_up")["level"] == "info"


ADAPTERS = {"server/logs.py": "the access log aiohttp's AppRunner takes: it logs through event()"}


def test_only_the_logs_use_logging() -> None:
    """Records go through event() and log_error(), so each has a registered event, its context
    and the secret filter: no other module imports logging, but the listed adapters."""
    root = Path(horkos.__file__).parent
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        name = path.relative_to(root).as_posix()
        if name.startswith("logs/") or name in ADAPTERS:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            if any(each == "logging" or each.startswith("logging.") for each in names):
                found.append(f"{name}:{node.lineno}")
    assert not found, f"log through horkos.logs.event or log_error, not logging: {found}"
