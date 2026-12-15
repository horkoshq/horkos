"""The CLI output kit: how every `horkos` command prints.

It follows design/guidelines/05-terminal-and-cli.md: state words from states.json, a symbol per
tone with an ASCII fallback, the terminal's own 16 colours only when it is a terminal, `--json`,
`error:` and `fix:` lines on standard error, and fixed exit codes. See "Adding a command" in
CONTRIBUTING.md for how a command uses it.
"""

from horkos.output.commands import (
    CHECKS,
    EVERY_DAY,
    GET_STARTED,
    HISTORY,
    TRY_AND_TEST,
    AsciiOption,
    ColorOption,
    JsonOption,
    QuietOption,
    command,
    merge_settings,
    new_app,
    store_settings,
)
from horkos.output.confirm import ask_line, confirm, confirm_typed
from horkos.output.console import Console, Item, JsonValue, Settings, state_item, tone_item
from horkos.output.context import ContextValue, register_context_line
from horkos.output.exit_codes import ExitCode
from horkos.output.failures import failure_id, failures_logged_by
from horkos.output.states import State, state
from horkos.output.terminal import ColorMode, clean
from horkos.output.tones import ToneName
from horkos.output.writes import YesOption, ask, stop

__all__ = [
    "CHECKS",
    "EVERY_DAY",
    "GET_STARTED",
    "HISTORY",
    "TRY_AND_TEST",
    "AsciiOption",
    "ColorMode",
    "ColorOption",
    "Console",
    "ContextValue",
    "ExitCode",
    "Item",
    "JsonOption",
    "JsonValue",
    "QuietOption",
    "Settings",
    "State",
    "ToneName",
    "YesOption",
    "ask",
    "ask_line",
    "clean",
    "command",
    "confirm",
    "confirm_typed",
    "failure_id",
    "failures_logged_by",
    "merge_settings",
    "new_app",
    "register_context_line",
    "state",
    "state_item",
    "stop",
    "store_settings",
    "tone_item",
]
