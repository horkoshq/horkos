"""horkos config set: change one setting in horkos.yaml, keeping its comments and layout.

It shows the change as a diff, checks the whole file as it would be, then asks before writing.
"""

from typing import Annotated

import typer

from horkos.config import CONFIG_NAME, SetValue, read_value, value_text
from horkos.config.commands.change import change, edit_or_fail, setting
from horkos.config.commands.options import ConfigOption
from horkos.output import Console, ExitCode, YesOption

KeyArgument = Annotated[
    str,
    typer.Argument(
        help="The setting to change, such as server.port or agents[0].model.", show_default=False
    ),
]
ValueArgument = Annotated[
    str,
    typer.Argument(
        help="Its new value, read as YAML reads it: 8800 is a number and true is true, while "
        "'\"8800\"' and '\"true\"', in quotes, are text.",
        show_default=False,
    ),
]


def set_command(
    out: Console,
    key: KeyArgument,
    value: ValueArgument,
    config: ConfigOption = None,
    yes: YesOption = False,
) -> None:
    path, facts = setting(out, key)
    edit_here = f"edit {CONFIG_NAME} to change {key}."
    if facts.holds_keys:
        what = f"{key} holds more than one value, and only a single value can be set here."
        out.fail(what, edit_here, ExitCode.USAGE, error_code="config.cant-set-here")
    try:
        parsed = read_value(value)
    except ValueError as error:
        out.fail(
            f"{value} isn't one value: {error}",
            "put the value in quotes.",
            ExitCode.USAGE,
            error_code="config.cant-set-here",
        )
    if isinstance(parsed, dict | list):
        out.fail(
            "Lists and mappings can't be set here.",
            edit_here,
            ExitCode.USAGE,
            error_code="config.cant-set-here",
        )
    text = value_text(parsed)
    change(
        out,
        config,
        edit_or_fail(out, lambda: SetValue(path, parsed)),
        yes,
        done=lambda file: f"Set {key} to {text} in {file}.",
        unchanged=lambda file: f"{key} is already {text} in {file}.",
    )
