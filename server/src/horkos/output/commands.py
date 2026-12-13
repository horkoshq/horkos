"""Typer apps and commands that share the kit's settings and output options.

Every `horkos` app is made with `new_app`, so help is plain text and an uncaught exception prints a
standard traceback: Typer's Rich panels draw boxes, and its pretty exceptions can print local
variables, secrets included.

Every command is registered with `command`. It adds the shared options, `--color`, `--ascii`,
`--json` and `--quiet`, defined once below, and passes the command a `Console` built from them.
The root app takes the same options, so `horkos --json check lines` and
`horkos check lines --json` mean the same thing. A command registered with a home group and a
one-line description is listed on the home screen that a bare `horkos` prints.
"""

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Concatenate

import typer

from horkos.output.console import Console, Settings
from horkos.output.terminal import ColorMode

SETTINGS_KEY = "horkos.output.settings"
ROOT_NAME = "horkos"

# The home screen's groups, in the order the design system gives, then Try and test and History,
# whichever module happens to be imported first. Groups registered later follow.
GET_STARTED = "Get started"
EVERY_DAY = "Every day"
CHECKS = "Checks"
# Commands that look at what happened in the room, such as the ledger's. Shown after the others.
HISTORY = "History"
# Commands for trying Horkos with no account, and for writing and testing scripts, such as
# horkos fake run. Shown after the others.
TRY_AND_TEST = "Try and test"
GROUP_ORDER = (GET_STARTED, EVERY_DAY, CHECKS, TRY_AND_TEST, HISTORY)

ColorOption = Annotated[
    ColorMode | None,
    typer.Option(
        "--color",
        help="When to use colour: auto (only in a terminal, and not with NO_COLOR or "
        "TERM=dumb), always or never.",
        show_default=False,
    ),
]
AsciiOption = Annotated[
    bool, typer.Option("--ascii", help="Print ASCII symbols instead of Unicode ones.")
]
JsonOption = Annotated[
    bool, typer.Option("--json", help="Print machine-readable JSON, with no symbols or colour.")
]
QuietOption = Annotated[
    bool, typer.Option("--quiet", help="Print only what needs attention, and no banner.")
]


@dataclass(frozen=True, slots=True)
class HomeCommand:
    """A command as the home screen lists it."""

    usage: str
    description: str
    group: str


_HOME: list[HomeCommand] = []


def home_commands() -> list[HomeCommand]:
    """The commands registered for the home screen, in registration order."""
    return list(_HOME)


def home_groups() -> list[tuple[str, list[HomeCommand]]]:
    """The home screen's groups that have commands, in the design system's order."""
    names: list[str] = list(GROUP_ORDER)
    names.extend(entry.group for entry in _HOME if entry.group not in names)
    groups = [(name, [entry for entry in _HOME if entry.group == name]) for name in names]
    return [(name, entries) for name, entries in groups if entries]


def add_home_command(entry: HomeCommand) -> None:
    """List `entry` on the home screen. Registering the same usage twice replaces it."""
    _HOME[:] = [existing for existing in _HOME if existing.usage != entry.usage]
    _HOME.append(entry)


def new_app(name: str, help: str, **settings: Any) -> typer.Typer:
    """Make a Typer app with plain-text help and standard tracebacks."""
    return typer.Typer(
        name=name,
        help=help,
        rich_markup_mode=None,
        pretty_exceptions_enable=False,
        add_completion=False,
        **settings,
    )


def merge_settings(
    base: Settings | None,
    color: ColorMode | None = None,
    ascii_flag: bool = False,
    json_flag: bool = False,
    quiet: bool = False,
) -> Settings:
    """Combine options given to the root with options given to the command, which win."""
    base = base or Settings()
    return Settings(
        color=color or base.color,
        ascii=ascii_flag or base.ascii,
        json=json_flag or base.json,
        quiet=quiet or base.quiet,
    )


def store_settings(ctx: typer.Context, settings: Settings) -> None:
    """Keep the root's settings where every command under it finds them."""
    ctx.meta[SETTINGS_KEY] = settings


def stored_settings(ctx: typer.Context) -> Settings | None:
    value = ctx.meta.get(SETTINGS_KEY)
    return value if isinstance(value, Settings) else None


_SHARED = (
    inspect.Parameter("horkos_ctx", inspect.Parameter.KEYWORD_ONLY, annotation=typer.Context),
    inspect.Parameter(
        "horkos_color", inspect.Parameter.KEYWORD_ONLY, annotation=ColorOption, default=None
    ),
    inspect.Parameter(
        "horkos_ascii", inspect.Parameter.KEYWORD_ONLY, annotation=AsciiOption, default=False
    ),
    inspect.Parameter(
        "horkos_json", inspect.Parameter.KEYWORD_ONLY, annotation=JsonOption, default=False
    ),
    inspect.Parameter(
        "horkos_quiet", inspect.Parameter.KEYWORD_ONLY, annotation=QuietOption, default=False
    ),
)


def _with_shared_options(
    func: Callable[Concatenate[Console, ...], None], usage: str
) -> Callable[..., None]:
    """Wrap `func` so that Typer sees its options plus the shared ones, and passes a Console."""
    # eval_str resolves string annotations, as in a module with `from __future__ import
    # annotations`: Typer reads the new signature as it is and would not resolve them.
    signature = inspect.signature(func, eval_str=True)
    own = list(signature.parameters.values())[1:]  # The first is the Console.

    def run(**kwargs: Any) -> None:
        ctx: typer.Context = kwargs.pop("horkos_ctx")
        settings = merge_settings(
            stored_settings(ctx),
            kwargs.pop("horkos_color"),
            kwargs.pop("horkos_ascii"),
            kwargs.pop("horkos_json"),
            kwargs.pop("horkos_quiet"),
        )
        func(Console(settings, command=usage), **kwargs)

    run.__name__ = func.__name__
    run.__doc__ = func.__doc__
    run.__signature__ = signature.replace(parameters=[*own, *_SHARED])  # type: ignore[attr-defined]
    run.__annotations__ = {parameter.name: parameter.annotation for parameter in (*own, *_SHARED)}
    return run


def usage_for(app: typer.Typer, name: str) -> str:
    """The command line that runs `name` on `app`, such as `horkos check lines`."""
    group = app.info.name
    parts = [ROOT_NAME] if group in (None, ROOT_NAME) else [ROOT_NAME, str(group)]
    return " ".join([*parts, name])


def command[**P](
    app: typer.Typer,
    name: str,
    *,
    help: str,
    group: str | None = None,
    description: str = "",
    usage: str | None = None,
) -> Callable[[Callable[Concatenate[Console, P], None]], Callable[Concatenate[Console, P], None]]:
    """Register a command on `app`, with the shared options, and list it on the home screen.

    The command's first parameter receives the `Console` to print with. Give `group` and a
    one-line `description` (sentence case, no full stop) to list the command on the home screen;
    leave `group` out for a command run by tools rather than people. `usage` overrides the
    command line shown there, for a command that takes an argument: `horkos go <turn>`.
    """

    line = usage_for(app, name)
    if group is not None and (not description or description.endswith(".") or "\n" in description):
        raise ValueError(f"{line}: give a one-line description with no full stop")

    def register(
        func: Callable[Concatenate[Console, P], None],
    ) -> Callable[Concatenate[Console, P], None]:
        app.command(name, help=help)(_with_shared_options(func, line.removeprefix("horkos ")))
        if group is not None:
            add_home_command(HomeCommand(usage or line, description, group))
        return func

    return register
