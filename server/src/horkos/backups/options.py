"""The options horkos backup, its subcommands and horkos restore share.

None takes a secret: a passphrase comes from the hidden prompt, --passphrase-stdin or the secrets
store, and a private key stays in its identity file, named by --identity (keys.py).
"""

from pathlib import Path
from typing import Annotated

import typer


def opt(*flags: str, text: str, metavar: str | None = None) -> object:
    return typer.Option(*flags, help=text, show_default=False, metavar=metavar)


OutputOption = Annotated[
    Path | None,
    opt(
        "--output",
        "-o",
        text="A folder, a file, or - for "
        "stdout. Without it, backups.destination, or backups/ in the state folder.",
    ),
]
EncryptOption = Annotated[
    bool, opt("--encrypt", text="Encrypt with a passphrase, asked twice hidden, in the age format.")
]
ToOption = Annotated[
    list[str] | None,
    opt(
        "--to",
        text="Encrypt to this age public key, age1...: nothing secret needed. Repeat for more.",
        metavar="<age1...>",
    ),
]
StdinOption = Annotated[
    bool,
    opt(
        "--passphrase-stdin",
        text="Read the passphrase from one line of standard input, for scripts.",
    ),
]
IdentityOption = Annotated[
    list[Path] | None,
    opt(
        "--identity",
        "-i",
        text="An age identity file holding the private key a backup was encrypted to. Repeatable.",
        metavar="<file>",
    ),
]
LogsOption = Annotated[bool, opt("--with-logs", text="Include the log files too.")]
NoConfigOption = Annotated[
    bool, opt("--no-config", text="Leave out the snapshot of horkos.yaml and its role files.")
]
