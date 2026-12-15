"""build_schema(): the JSON Schema of horkos.yaml, draft 2020-12, written from HorkosConfig.

Pydantic writes the schema from the models. Each rule a model checks in code carries its schema
form beside it, as json_schema_extra on its type or field, so nothing here adds a rule. This module
adds only what belongs to the document: $schema, $id, its title and description. It also leaves
out each field's title, which Pydantic makes from the key's name and editors would show as noise,
and joins each description's lines, which the docstrings wrap.
"""

import json
from typing import cast

from pydantic.json_schema import GenerateJsonSchema, JsonSchemaMode, JsonSchemaValue
from pydantic_core import CoreSchema

from horkos.config.root import HorkosConfig

SITE_URL = "https://horkoshq.github.io/horkos/"
"""The docs site, as site_url in mkdocs.yml names it."""

SCHEMA_URL = f"{SITE_URL}schema/horkos.schema.json"
"""Where the schema is published, and its $id. The docs site serves docs/schema/ there."""

DIALECT = "https://json-schema.org/draft/2020-12/schema"

CANT_EXPRESS = {
    "unique-agent-ids": "Each agent's id is used by one agent only.",
    "unique-repos": "Each repo's id, path and github is used by one entry only: paths as "
    "written, and github in any case, as GitHub reads it.",
    "handle-not-agent-id": "The operator's handle isn't also an agent's id.",
    "role-files-exist": "Each role file exists, is a file, and is inside the folder that holds "
    "horkos.yaml, even through a link.",
    "fake-script-valid": "The fake engine's script exists, is a file inside the folder that "
    "holds horkos.yaml, even through a link, and is a valid script.",
    "text-trimmed": "Spaces around text are removed before it's checked, so ' dana ' is the id "
    "dana. The schema checks the text as written.",
    "whole-number-with-point": "A port written with a decimal point, such as 8787.0, isn't a "
    "whole number to the loader. JSON Schema counts it as one.",
    "engine-accepts-choice": "A model or effort the configured engine accepts: each model is one "
    "it knows or one under models.extra_models, each effort is one its model has, a preset of "
    "yours has an effort when the engine has effort levels, and an extra model is one it "
    "doesn't already know.",
    "preset-exists": "Each preset named is a built-in one or one under models.presets.",
    "role-in-use": "Each name under models.roles is the name of a role file an agent follows, "
    "and no two different role files share it.",
    "log-total-holds-a-file": "logging.max_total_mb is at least logging.max_file_mb.",
    "default-title-fits": "rooms.default_title, filled in with a 19-digit room number and a "
    "date, is a title rooms accept: no control character, and no longer than "
    "rooms.title_max_chars.",
    "main-title-fits": "threads.main_title is a title threads accept: no control character, and "
    "no longer than threads.title_max_chars.",
    "message-prefix-not-room-prefix": "messages.id_prefix isn't the same as rooms.id_prefix.",
    "file-prefix-unique": "files.id_prefix is neither rooms.id_prefix nor messages.id_prefix.",
    "quota-holds-a-file": "files.room_quota_bytes is at least files.max_bytes.",
    "addresses-valid": "Each IPv6 address in server.allowed_hosts and server.allowed_origins is "
    "a real address, and each entry of server.trusted_proxies is a real address or a CIDR "
    "range with no bits set after its prefix.",
}
"""The rules the loader checks that JSON Schema can't say, by a short name, each with a line
that says it. Most compare values with each other, read the disk, or need the capability table
of the configured engine; text-trimmed and whole-number-with-point are about how a value is
written, which JSON Schema doesn't see."""


class _Generator(GenerateJsonSchema):
    def field_title_should_be_set(self, schema: object) -> bool:
        return False

    def generate(self, schema: CoreSchema, mode: JsonSchemaMode = "validation") -> JsonSchemaValue:
        body = _one_line_descriptions(super().generate(schema, mode=mode))
        del body["title"]  # The model's name, HorkosConfig: the file's name reads better.
        head = {"$schema": DIALECT, "$id": SCHEMA_URL, "title": "horkos.yaml"}
        return head | {"description": body.pop("description")} | body


def _one_line_descriptions(value: JsonSchemaValue) -> JsonSchemaValue:
    """`value` with each description's wrapped lines joined into one."""
    result: JsonSchemaValue = {}
    for key, inner in value.items():
        if key == "description" and isinstance(inner, str):
            result[key] = " ".join(inner.split())
        elif isinstance(inner, dict):
            result[key] = _one_line_descriptions(cast(JsonSchemaValue, inner))
        elif isinstance(inner, list):
            result[key] = [
                _one_line_descriptions(cast(JsonSchemaValue, each))
                if isinstance(each, dict)
                else each
                for each in cast(list[object], inner)
            ]
        else:
            result[key] = inner
    return result


def build_schema() -> JsonSchemaValue:
    """The JSON Schema of horkos.yaml: what an editor checks the file against.

    It accepts what load_config accepts, except for the rules in CANT_EXPRESS.
    """
    return HorkosConfig.model_json_schema(mode="validation", schema_generator=_Generator)


def schema_text() -> str:
    """The schema as the published file holds it: 2-space indent, LF, a final newline."""
    return json.dumps(build_schema(), indent=2, ensure_ascii=False) + "\n"
