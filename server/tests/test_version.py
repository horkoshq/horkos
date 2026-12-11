from importlib.metadata import entry_points, version

import gatehouse
from gatehouse import cli


def test_version_matches_installed_metadata() -> None:
    assert gatehouse.__version__ == version("gatehouse")


def test_console_script_points_at_cli_main() -> None:
    (script,) = entry_points(group="console_scripts", name="gatehouse")
    assert script.load() is cli.main
