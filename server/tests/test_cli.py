import importlib
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from gatehouse import __version__
from gatehouse.cli import app, version_callback

runner = CliRunner()


def test_version_option_prints_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_help_exits_zero() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "--version" in result.stdout


def test_version_callback_does_nothing_without_the_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    version_callback(False)
    assert capsys.readouterr().out == ""


def test_python_dash_m_prints_version() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "gatehouse", "--version"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == __version__


def test_importing_main_module_does_not_run_the_cli(
    capsys: pytest.CaptureFixture[str],
) -> None:
    importlib.import_module("gatehouse.__main__")
    assert capsys.readouterr().out == ""
