"""The JSON Schema of horkos.yaml, and the facts about each key that are read from it.

build_schema() writes the schema from the models; config_facts() reads each key's description,
type, default and rules back from it, for the reference page and `horkos config explain`.
reference_page() writes the reference page. Import from horkos.config.
"""

from horkos.config.schema.build import CANT_EXPRESS, SCHEMA_URL, build_schema, schema_text
from horkos.config.schema.example import full_example
from horkos.config.schema.fields import KeyFacts, config_facts, facts_pattern, find_facts
from horkos.config.schema.reference import reference_page
from horkos.config.schema.words import value_text

__all__ = [
    "CANT_EXPRESS",
    "SCHEMA_URL",
    "KeyFacts",
    "build_schema",
    "config_facts",
    "facts_pattern",
    "find_facts",
    "full_example",
    "reference_page",
    "schema_text",
    "value_text",
]
