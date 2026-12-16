from __future__ import annotations

import subprocess
import sys
from typing import Annotated

import pytest
import typer
from typer.testing import CliRunner

from horkos.checks.cli import check_app
from horkos.cli import app
from horkos.hooks_cli import hooks_app
from horkos.output import (
    CHECKS,
    GET_STARTED,
    HISTORY,
    TRY_AND_TEST,
    ColorMode,
    Console,
    Settings,
    command,
    merge_settings,
    new_app,
)
from horkos.output.commands import home_commands, home_groups, usage_for

runner = CliRunner()


def group_app(name: str) -> typer.Typer:
    """An app with a callback, so Typer keeps its one command as a subcommand."""
    made = new_app(name, f"{name} commands.")
    made.callback()(lambda: None)
    return made


BOX_DRAWING = set("\u2500\u2502\u250c\u2510\u2514\u2518\u256d\u256e\u256f\u2570")


def test_merge_settings_lets_the_command_win() -> None:
    root = Settings(color=ColorMode.NEVER, ascii=True)
    assert merge_settings(root) == root
    assert merge_settings(None) == Settings()
    merged = merge_settings(root, ColorMode.ALWAYS, json_flag=True, quiet=True)
    assert merged == Settings(ColorMode.ALWAYS, ascii=True, json=True, quiet=True)


def test_every_app_has_plain_help_and_no_pretty_exceptions() -> None:
    for each in (app, check_app, hooks_app):
        assert each.rich_markup_mode is None
        assert each.pretty_exceptions_enable is False


@pytest.mark.parametrize(
    "args", [["--help"], ["check", "--help"], ["check", "lines", "--help"], ["hooks", "--help"]]
)
def test_help_is_plain_text(args: list[str]) -> None:
    result = runner.invoke(app, args, color=True)
    assert result.exit_code == 0
    assert "\x1b" not in result.stdout
    assert not BOX_DRAWING & set(result.stdout)
    assert result.stdout.startswith("Usage: ")


def test_help_shows_the_shared_options_on_commands_but_not_on_hooks() -> None:
    lines = runner.invoke(app, ["check", "lines", "--help"]).stdout
    for option in ("--color", "--ascii", "--json", "--quiet"):
        assert option in lines
    assert "--json" not in runner.invoke(app, ["hooks", "line-cap", "--help"]).stdout


def test_a_usage_error_is_plain_and_exits_2() -> None:
    result = runner.invoke(app, ["check", "lines", "--no-such-option"])
    assert result.exit_code == 2
    assert not BOX_DRAWING & set(result.stderr)
    assert "No such option: --no-such-option" in result.stderr
    result = runner.invoke(app, ["--color", "sometimes"])
    assert result.exit_code == 2


def test_an_uncaught_exception_prints_a_standard_traceback_without_locals() -> None:
    script = (
        "from horkos.output import new_app\n"
        "app = new_app('t', 'h')\n"
        "@app.command()\n"
        "def boom() -> None:\n"
        "    secret = 'hunter2-' + 'token'\n"
        "    raise RuntimeError('broke')\n"
        "app()\n"
    )
    completed = subprocess.run(  # noqa: S603 - the test's own script, with this Python.
        [sys.executable, "-c", script], capture_output=True, text=True, check=False, timeout=60
    )
    assert completed.returncode == 1
    assert completed.stderr.startswith("Traceback (most recent call last):")
    assert "RuntimeError: broke" in completed.stderr
    assert "hunter2-token" not in completed.stderr
    assert not BOX_DRAWING & set(completed.stderr)


def test_the_checks_are_registered_in_the_checks_group() -> None:
    """Each group lists its commands in registration order. Groups register as their modules are
    imported, which a test's own imports can change, so each group is compared on its own."""
    registered = [(entry.usage, entry.group) for entry in home_commands()]
    expected = [
        ("horkos config validate", GET_STARTED),
        ("horkos config explain [key]", GET_STARTED),
        ("horkos config models", GET_STARTED),
        ("horkos config set", GET_STARTED),
        ("horkos config unset", GET_STARTED),
        ("horkos config schema", GET_STARTED),
        ("horkos config migrate", GET_STARTED),
        ("horkos check lines", CHECKS),
        ("horkos check generated", CHECKS),
        ("horkos check licenses", CHECKS),
        ("horkos check audit", CHECKS),
        ("horkos check hashes", CHECKS),
        ("horkos check terms", CHECKS),
        ("horkos check commit-title", CHECKS),
        ("horkos fake run <script>", TRY_AND_TEST),
        ("horkos ledger list", HISTORY),
        ("horkos ledger show <seq>", HISTORY),
        ("horkos ledger stats", HISTORY),
        ("horkos ledger export", HISTORY),
        ("horkos ledger path", HISTORY),
        ("horkos ledger check", HISTORY),
        ("horkos ledger migrate", HISTORY),
        ("horkos sample create <path>", TRY_AND_TEST),
        ("horkos secret set <name>", GET_STARTED),
        ("horkos secret list", GET_STARTED),
        ("horkos secret check", GET_STARTED),
        ("horkos state path", HISTORY),
        ("horkos state list", HISTORY),
        ("horkos state attach <folder>", HISTORY),
        ("horkos roles check", GET_STARTED),
        ("horkos roles show <agent>", GET_STARTED),
        ("horkos repos", GET_STARTED),
        ("horkos repos check", CHECKS),
        ("horkos repos add <path>", GET_STARTED),
        ("horkos repos remove <id>", GET_STARTED),
        ("horkos rooms", "Every day"),
        ("horkos rooms show <room>", "Every day"),
        ("horkos rooms new", "Every day"),
        ("horkos rooms rename <room>", "Every day"),
        ("horkos rooms pause <room>", "Every day"),
        ("horkos rooms resume <room>", "Every day"),
        ("horkos rooms end <room>", "Every day"),
        ("horkos threads", "Every day"),
        ("horkos post <text>", "Every day"),
        ("horkos read", "Every day"),
        ("horkos files", "Every day"),
        ("horkos files check", CHECKS),
        ("horkos serve", GET_STARTED),
        ("horkos stop", GET_STARTED),
        ("horkos open", "Every day"),
        ("horkos logs", "Every day"),
        ("horkos backup", "Every day"),
        ("horkos restore <file>", "Every day"),
    ]
    assert sorted(registered) == sorted(expected)
    for group in {group for _, group in expected}:
        mine = [usage for usage, each in registered if each == group]
        assert mine == [usage for usage, each in expected if each == group]
    assert all("hooks" not in entry.usage for entry in home_commands())


@pytest.mark.usefixtures("clean_registries")
def test_groups_follow_the_design_order_then_registration_order() -> None:
    root = group_app("horkos")
    later = group_app("room")

    @command(later, "tail", help="Tail.", group="Room", description="Follow the room")
    def tail(out: Console) -> None:
        out.summary("tailing")

    @command(
        root,
        "go",
        help="GO.",
        group="Every day",
        description="Give the GO",
        usage="horkos go <turn>",
    )
    def go(out: Console) -> None:
        out.summary("go")

    @command(root, "init", help="Init.", group="Get started", description="Create horkos.yaml")
    def init(out: Console) -> None:
        out.summary("init")

    groups = [name for name, _ in home_groups()]
    assert groups == ["Get started", "Every day", "Checks", "Try and test", "History", "Room"]
    usages = [entry.usage for _, entries in home_groups() for entry in entries]
    assert usages.index("horkos init") < usages.index("horkos go <turn>")
    assert usages.index("horkos go <turn>") < usages.index("horkos check lines")
    assert usages[-1] == "horkos room tail"
    assert usage_for(root, "init") == "horkos init"
    assert usage_for(later, "tail") == "horkos room tail"
    assert runner.invoke(later, ["tail"]).stdout == "tailing\n"
    tail(Console())
    go(Console())
    init(Console())


@pytest.mark.usefixtures("clean_registries")
def test_a_home_description_must_be_one_line_without_a_full_stop() -> None:
    hidden = group_app("x")
    with pytest.raises(ValueError, match="no full stop"):
        command(hidden, "bad", help="Bad.", group=CHECKS, description="Ends with one.")
    with pytest.raises(ValueError, match="no full stop"):
        command(hidden, "bad", help="Bad.", group=CHECKS)
    with pytest.raises(ValueError, match="one-line"):
        command(hidden, "bad", help="Bad.", group=CHECKS, description="Two\nlines")

    @command(hidden, "tool", help="For tools.")
    def tool(out: Console, name: Annotated[str, typer.Argument()] = "x") -> None:
        out.summary(f"hello {name}")

    assert all(entry.usage != "horkos x tool" for entry in home_commands())
    assert runner.invoke(hidden, ["tool", "you", "--quiet"]).stdout == ""
    assert runner.invoke(hidden, ["tool", "you"]).stdout == "hello you\n"
    tool(Console())
