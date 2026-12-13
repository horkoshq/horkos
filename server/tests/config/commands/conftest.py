"""Run the config commands in a folder of their own, with no HORKOS_ variable from outside."""

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name in list(os.environ):
        # HORKOS_STATE_HOME stays: tests/conftest.py points it at the test's own state root.
        if name.upper().startswith("HORKOS_") and name.upper() != "HORKOS_STATE_HOME":
            monkeypatch.delenv(name)
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.chdir(tmp_path)
    return tmp_path
