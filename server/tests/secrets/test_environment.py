"""environment.py: child_environment scrubs every HORKOS_SECRET_ variable, and a real child
process started with it can't see one."""

import json
import subprocess
import sys

import pytest

from horkos.secrets import child_environment
from tests.secrets.kit import assert_hidden, plain_secret


def test_secret_variables_are_removed_in_any_case() -> None:
    base = {
        "HORKOS_SECRET_ACME_KEY": "a",
        "HORKOS_SECRET_ACME_KEY_FILE": "/run/secrets/acme",
        "horkos_secret_lower": "b",
        "HORKOS_CONFIG": "horkos.yaml",
        "PATH": "/usr/bin",
    }
    assert child_environment(base=base) == {"HORKOS_CONFIG": "horkos.yaml", "PATH": "/usr/bin"}


def test_extra_is_added_over_the_base() -> None:
    result = child_environment({"ANTHROPIC_API_KEY": "k", "PATH": "/bin"}, base={"PATH": "/x"})
    assert result == {"ANTHROPIC_API_KEY": "k", "PATH": "/bin"}


def test_extra_cant_pass_a_horkos_secret_variable() -> None:
    with pytest.raises(ValueError, match="HORKOS_SECRET_ACME"):
        child_environment({"HORKOS_SECRET_ACME": "x"})


def test_the_default_base_is_this_process_and_is_copied(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HORKOS_SECRET_ACME_KEY", plain_secret())
    monkeypatch.setenv("ACME_SETTING", "on")
    result = child_environment()
    assert result["ACME_SETTING"] == "on"
    assert not any(name.upper().startswith("HORKOS_SECRET_") for name in result)
    result["ACME_SETTING"] = "changed"
    assert child_environment()["ACME_SETTING"] == "on"


def test_a_child_process_cant_see_the_parents_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    value = plain_secret()
    monkeypatch.setenv("HORKOS_SECRET_ACME_KEY", value)
    monkeypatch.setenv("HORKOS_SECRET_OTHER_FILE", "/run/secrets/other")
    script = "import json, os; print(json.dumps(dict(os.environ)))"
    completed = subprocess.run(  # noqa: S603 - this Python, a fixed script.
        [sys.executable, "-c", script],
        env=child_environment({"ACME_PASSED": "yes"}),
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    seen = json.loads(completed.stdout)
    assert not [name for name in seen if name.upper().startswith("HORKOS_SECRET_")]
    assert seen["ACME_PASSED"] == "yes"
    assert_hidden(value, completed.stdout, completed.stderr)
