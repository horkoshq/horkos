"""The --config option, which every `horkos config` command takes."""

from pathlib import Path
from typing import Annotated

import typer

from horkos.config import CONFIG_NAME, CONFIG_VARIABLE

ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        help=f"The {CONFIG_NAME} to read. Without it, the file {CONFIG_VARIABLE} names is read, "
        f"or else the first {CONFIG_NAME} in the current folder or a folder above it.",
        show_default=False,
    ),
]
