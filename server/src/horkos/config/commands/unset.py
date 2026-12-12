"""horkos config unset: remove a setting from horkos.yaml, so its default applies, keeping the
file's other comments and layout."""

from typing import Annotated

import typer

from horkos.config import CONFIG_NAME, DeleteKey
from horkos.config.commands.change import change, edit_or_fail, setting
from horkos.config.commands.options import ConfigOption
from horkos.config.commands.writing import YesOption
from horkos.output import Console, ExitCode

KeyArgument = Annotated[
    str,
    typer.Argument(
        help="The setting to remove, such as server.port, or a whole section, such as server.",
        show_default=False,
    ),
]


def unset_command(
    out: Console, key: KeyArgument, config: ConfigOption = None, yes: YesOption = False
) -> None:
    path, _ = setting(out, key)
    if isinstance(path.parts[-1], int):
        out.fail(
            f"{key} is an item of a list, and unset removes keys only.",
            f"edit {CONFIG_NAME} to remove it.",
            ExitCode.USAGE,
        )
    change(
        out,
        config,
        edit_or_fail(out, lambda: DeleteKey(path)),
        yes,
        done=lambda file: f"Unset {key} in {file}.",
        unchanged=lambda file: f"{key} is already unset in {file}.",
    )
