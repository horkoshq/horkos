from importlib.metadata import entry_points, version

import horkos
from horkos import cli


def test_version_matches_installed_metadata() -> None:
    assert horkos.__version__ == version("horkos-cli")


def test_console_script_points_at_cli_main() -> None:
    (script,) = entry_points(group="console_scripts", name="horkos")
    assert script.load() is cli.main
