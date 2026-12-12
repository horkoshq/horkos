"""The schema accepts exactly what the loader accepts, case by case, except the CANT_EXPRESS rules.

Each case is written as JSON, which is YAML 1.2, so the loader and the schema read the same data.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from horkos.config import CANT_EXPRESS, ConfigLoadError, build_schema, config_facts, load_config
from tests.config.schema.cases import CASES, Case

VALIDATOR: Any = Draft202012Validator(build_schema())
SCRIPT = "default: [silent]\n"
"""What a fake engine script holds, unless its case says otherwise."""


def loads(case: Case, folder: Path) -> bool:
    """Whether load_config accepts the case, written to horkos.yaml in `folder`."""
    for name in case.files:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        default = SCRIPT if name.endswith((".yaml", ".yml")) else "You review.\n"
        (folder / name).write_text(case.contents.get(name, default), encoding="utf-8")
    file = folder / "horkos.yaml"
    file.write_text(json.dumps(case.data), encoding="utf-8")
    try:
        load_config(file, environ={}, cwd=folder)
    except ConfigLoadError:
        return False
    return True


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_the_loader_and_the_schema_agree(case: Case, tmp_path: Path) -> None:
    by_loader = loads(case, tmp_path)
    by_schema = VALIDATOR.is_valid(case.data)
    assert by_loader == case.valid, "the loader's verdict isn't the case's"
    if case.cant_express:
        assert case.cant_express in CANT_EXPRESS
        assert by_schema != by_loader, f"the schema now says {case.cant_express}: untag the case"
    else:
        assert by_schema == by_loader, "the schema and the loader disagree"


def test_every_key_has_a_case() -> None:
    covered = {key for case in CASES for key in case.keys}
    missing = [each.path for each in config_facts() if each.path not in covered]
    assert not missing, f"add a case to tests/config/schema/cases.py for {missing}"
    assert covered <= {each.path for each in config_facts()}


def test_every_key_has_a_valid_and_an_invalid_case() -> None:
    one_sided = [
        each.path
        for each in config_facts()
        if {case.valid for case in CASES if each.path in case.keys and not case.cant_express}
        != {True, False}
    ]
    assert not one_sided


def test_every_rule_the_schema_cant_express_is_shown_by_a_case() -> None:
    assert {case.cant_express for case in CASES if case.cant_express} == set(CANT_EXPRESS)


def test_case_names_are_unique() -> None:
    names = [case.name for case in CASES]
    assert len(names) == len(set(names))
