"""The isolated git runner: the version check, the environment, and failures."""

from pathlib import Path

import pytest

from horkos.sample import SampleError
from horkos.sample.git import (
    FIXED_CONFIG,
    Git,
    Isolation,
    environment,
)


@pytest.fixture
def isolation(tmp_path: Path) -> Isolation:
    made = Isolation(tmp_path / "private")
    made.make()
    return made


def test_environment_inherits_nothing_but_path(
    monkeypatch: pytest.MonkeyPatch, isolation: Isolation
) -> None:
    monkeypatch.setenv("GIT_DIR", "/elsewhere/.git")
    monkeypatch.setenv("GIT_INDEX_FILE", "/elsewhere/index")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Someone Real")
    monkeypatch.delenv("SYSTEMROOT", raising=False)
    env = environment(isolation, {"user.signingKey": "key"})
    assert not {"GIT_DIR", "GIT_INDEX_FILE", "GIT_AUTHOR_NAME", "SYSTEMROOT"} & env.keys()
    assert env["HOME"] == str(isolation.home)
    settings = {
        env[f"GIT_CONFIG_KEY_{index}"]: env[f"GIT_CONFIG_VALUE_{index}"]
        for index in range(int(env["GIT_CONFIG_COUNT"]))
    }
    assert settings == {
        **FIXED_CONFIG,
        "core.hooksPath": str(isolation.empty),
        "user.signingKey": "key",
    }


def test_environment_keeps_systemroot_for_windows(
    monkeypatch: pytest.MonkeyPatch, isolation: Isolation
) -> None:
    monkeypatch.setenv("SYSTEMROOT", r"C:\Windows")
    assert environment(isolation, {})["SYSTEMROOT"] == r"C:\Windows"


def test_the_caller_s_config_never_reaches_git(
    monkeypatch: pytest.MonkeyPatch, isolation: Isolation, tmp_path: Path
) -> None:
    # `git -c` hands its settings to the commands it starts through GIT_CONFIG_PARAMETERS.
    monkeypatch.setenv("GIT_CONFIG_PARAMETERS", "'core.autocrlf'='true'")
    git = Git(tmp_path, isolation)
    assert git.output("config", "--get", "core.autocrlf") == "false"
    assert git.output("config", "--get", "init.defaultBranch") == "main"


def test_run_explains_a_failed_command(isolation: Isolation, tmp_path: Path) -> None:
    git = Git(tmp_path, isolation)
    with pytest.raises(SampleError, match="git rev-parse --verify nothing failed") as caught:
        git.run("rev-parse", "--verify", "nothing")
    assert "not a git repository" in caught.value.what


def test_run_returns_the_failure_when_told_not_to_check(
    isolation: Isolation, tmp_path: Path
) -> None:
    result = Git(tmp_path, isolation).run("rev-parse", "--verify", "nothing", check=False)
    assert result.returncode != 0
