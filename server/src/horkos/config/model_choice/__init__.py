"""Which model and effort level each agent runs at: the capability table, the rules that need it,
and resolve(), which says where each part came from. Import from horkos.config.

capabilities.py lists, for each engine, the models it accepts and their effort levels, and
table.py answers every question about it. Some engines have no effort levels: ask has_efforts().
"""

from horkos.config.model_choice.capabilities import CAPABILITIES
from horkos.config.model_choice.check import check_choices
from horkos.config.model_choice.in_use import table_in_use, using_table
from horkos.config.model_choice.resolve import Layer, Resolved, SetBy, resolve, set_by_words
from horkos.config.model_choice.roles import role_name
from horkos.config.model_choice.table import (
    Capabilities,
    EngineFacts,
    ModelFacts,
    PresetFacts,
    engine_facts,
    has_efforts,
)

__all__ = [
    "CAPABILITIES",
    "Capabilities",
    "EngineFacts",
    "Layer",
    "ModelFacts",
    "PresetFacts",
    "Resolved",
    "SetBy",
    "check_choices",
    "engine_facts",
    "has_efforts",
    "resolve",
    "role_name",
    "set_by_words",
    "table_in_use",
    "using_table",
]
