"""build_schema(): the document's own keys, the published copy, and the rules beside each type."""

import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from horkos.config import CANT_EXPRESS, SCHEMA_URL, build_schema, reference_page, schema_text

ROOT = Path(__file__).resolve().parents[4]


def test_the_schema_is_draft_2020_12_with_its_published_address() -> None:
    schema = build_schema()
    assert list(schema)[:4] == ["$schema", "$id", "title", "description"]
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["$id"] == SCHEMA_URL
    assert schema["title"] == "horkos.yaml"
    Draft202012Validator.check_schema(schema)


def test_the_address_is_on_the_docs_site() -> None:
    mkdocs = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    site_url = re.search(r"^site_url: (\S+)$", mkdocs, re.MULTILINE)
    assert site_url is not None
    assert f"{site_url[1]}schema/horkos.schema.json" == SCHEMA_URL


def test_fields_have_no_titles_and_descriptions_are_one_line() -> None:
    text = schema_text()
    agent = build_schema()["$defs"]["Agent"]["properties"]["id"]
    assert "title" not in agent
    assert "\\n" not in text


def test_the_text_is_deterministic_with_two_spaces_and_a_final_newline() -> None:
    text = schema_text()
    assert text == schema_text()
    assert text.endswith("}\n")
    assert "\r" not in text
    assert text.splitlines()[1].startswith('  "$schema"')
    assert json.loads(text) == build_schema()


def test_the_committed_files_match_the_models() -> None:
    fix = "run `just config-docs` and commit the result"
    schema = (ROOT / "docs" / "schema" / "horkos.schema.json").read_bytes()
    assert schema == schema_text().encode("utf-8"), fix
    page = (ROOT / "docs" / "reference" / "configuration.md").read_bytes()
    assert page == reference_page().encode("utf-8"), fix


def test_each_rule_in_code_has_its_schema_form() -> None:
    schema = build_schema()
    defs, properties = schema["$defs"], schema["properties"]
    assert defs["OperatorSection"]["properties"]["handle"]["pattern"] == (
        "^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$"
    )
    role = defs["Agent"]["properties"]["role"]
    assert role["pattern"] == r"\.md$"
    assert len(role["allOf"]) == 3
    assert defs["ServerSection"]["properties"]["host"]["enum"] == ["127.0.0.1", "::1", "localhost"]
    reserved = properties["agents"]["allOf"][0]["items"]["properties"]["id"]["not"]["enum"]
    assert reserved == ["operator", "all", "everyone", "room"]
    assert properties["agents"]["maxContains"] == 1
    engine = properties["engine"]
    assert "oneOf" not in engine
    assert engine["properties"]["kind"]["default"] == "claude-code"


def test_the_rules_it_cant_express_are_each_one_line() -> None:
    assert set(CANT_EXPRESS) == {
        "unique-agent-ids",
        "unique-repos",
        "handle-not-agent-id",
        "log-total-holds-a-file",
        "role-files-exist",
        "fake-script-valid",
        "text-trimmed",
        "whole-number-with-point",
        "engine-accepts-choice",
        "preset-exists",
        "role-in-use",
        "addresses-valid",
        "default-title-fits",
        "main-title-fits",
        "message-prefix-not-room-prefix",
        "file-prefix-unique",
        "quota-holds-a-file",
    }
    assert all(line.endswith(".") and "\n" not in line for line in CANT_EXPRESS.values())
