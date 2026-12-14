"""Fake versions 1 to 3 of horkos.yaml, and the two migrations between them, for the tests.

Version 1 called engine.auth sign_in, and version 2 kept port at the top of the file. Migrated
to version 3, a file of either is a valid horkos.yaml of today, so load_config's checks pass.
use_fake_versions makes them the registry, and 3 the current version.
"""

import pytest

from horkos.config import ConfigDocument, KeyPath, Migration, move_key, rename_key, set_value

V1 = """\
# yaml-language-server: $schema=https://horkoshq.github.io/horkos/schema/horkos.schema.json
version: 1  # The format of this file.

project:
  name: Acme
operator:
  name: Dana Ortiz
  handle: dana
repos:
  - id: acme
    path: ~/code/acme
agents:
  - id: reviewer
    role: roles/reviewer.md
# Where the room server listens.
port: 8800  # Not 8787: that one is taken.
engine:
  kind: claude-code
  # Sign in with an API key, kept outside this file.
  sign_in: api-key  # Never the key itself.
"""
"""A version 1 file, with comments on and around every key the migrations touch."""

V3 = """\
# yaml-language-server: $schema=https://horkoshq.github.io/horkos/schema/horkos.schema.json
version: 3  # The format of this file.

project:
  name: Acme
operator:
  name: Dana Ortiz
  handle: dana
repos:
  - id: acme
    path: ~/code/acme
agents:
  - id: reviewer
    role: roles/reviewer.md
engine:
  kind: claude-code
  # Sign in with an API key, kept outside this file.
  auth: api-key  # Never the key itself.
server:
  # Where the room server listens.
  port: 8800  # Not 8787: that one is taken.
"""
"""V1 migrated to version 3: the comments went with their keys."""


def _rename_sign_in(document: ConfigDocument) -> None:
    rename_key(document, KeyPath.parse("engine.sign_in"), "auth")


def _move_port(document: ConfigDocument) -> None:
    if "server" not in document.root:
        set_value(document, KeyPath.parse("server"), {})
    move_key(document, KeyPath.parse("port"), KeyPath.parse("server"))


FAKE_MIGRATIONS = (
    Migration(1, "Rename engine.sign_in to engine.auth", _rename_sign_in),
    Migration(2, "Move port into server", _move_port),
)


def use_fake_versions(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make 3 the current version, and FAKE_MIGRATIONS the registry horkos config migrate runs."""
    monkeypatch.setattr("horkos.config.root.CURRENT_VERSION", 3)
    monkeypatch.setattr("horkos.config.migrations.version.CURRENT_VERSION", 3)
    monkeypatch.setattr("horkos.config.commands.migrate._registry", FAKE_MIGRATIONS)
