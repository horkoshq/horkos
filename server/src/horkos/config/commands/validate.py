"""horkos config validate: load horkos.yaml, and say that it's valid or list every problem."""

import textwrap
from dataclasses import replace
from pathlib import Path, PurePath
from typing import NoReturn

import typer

from horkos.config import ConfigLoadError, ConfigProblem, LoadedConfig, Source, load_config
from horkos.config.commands.options import ConfigOption
from horkos.output import Console, ExitCode, Item, JsonValue, ToneName, tone_item

DETAIL_INDENT = 6
"""Where an item's lines under it start, with room for an ASCII symbol such as [x]."""
MIN_ROOM = 40
"""The narrowest a problem's message wraps, however narrow the terminal."""


def shown(file: Path) -> str:
    """The file as the user should see it: from the current folder when it's inside it."""
    folder = Path.cwd()
    return str(file.relative_to(folder) if file.is_relative_to(folder) else file)


def load(out: Console, config: Path | None) -> LoadedConfig:
    """Load the config, or print every problem and exit 3."""
    try:
        return load_config(config)
    except ConfigLoadError as error:
        show_problems(out, error)


def source_data(source: Source | None) -> JsonValue:
    """Where a value was set, as --json prints it, or None when it wasn't set."""
    if source is None:
        return None
    path = str(source.path) if source.path is not None else None
    return {
        "kind": source.kind,
        "path": path,
        "line": source.line,
        "column": source.column,
        "name": source.name,
    }


def problem_data(problem: ConfigProblem) -> dict[str, JsonValue]:
    """One problem as --json prints it."""
    key = str(problem.key) if problem.key is not None and problem.key.parts else None
    return {
        "code": problem.code,
        "key": key,
        "source": source_data(problem.source),
        "message": problem.message,
        "fix": problem.fix,
    }


def problem_item(problem: ConfigProblem, width: int) -> Item:
    """The place and the key on the item's line, then the message and the fix under it,
    wrapped to fit the terminal."""
    data = problem_data(problem)
    cells = [str(problem.source) if problem.source is not None else "", str(data["key"] or "")]
    room = max(width - DETAIL_INDENT, MIN_ROOM)
    lines = _wrap(problem.message, room)
    if problem.fix:
        lines += _wrap(f"fix: {problem.fix}", room, "     ")
    cells = [cell for cell in cells if cell]
    if not cells:  # A problem with no place, such as no file found: the message leads.
        cells, lines = [lines[0]], lines[1:]
    return replace(tone_item(ToneName.DANGER, *cells), details=tuple(lines))


def _wrap(text: str, room: int, indent: str = "") -> list[str]:
    return textwrap.wrap(
        text, room, subsequent_indent=indent, break_long_words=False, break_on_hyphens=False
    )


def show_problems(
    out: Console,
    error: ConfigLoadError,
    *,
    what: str = "The config",
    check: str = "horkos config validate",
) -> NoReturn:
    """Print every problem, compiler style, and a summary, then exit 3. `what` names the file
    when no problem has a place, and `check` is the command that checks it again."""
    problems = error.problems
    files = list(dict.fromkeys(p.source.path for p in problems if p.source and p.source.path))
    file: PurePath | None = files[0] if files else None
    count = f"{len(problems)} problem{'' if len(problems) == 1 else 's'}"
    if out.json_mode:
        out.json(
            {
                "ok": False,
                "file": str(file) if file is not None else None,
                "problems": [problem_data(problem) for problem in problems],
            }
        )
    else:
        out.items([problem_item(problem, out.width()) for problem in problems])
        named = " and ".join(str(each) for each in files)  # horkos.yaml and its script, at most.
        summary = f"{count} in {named}." if files else f"{what} couldn't be loaded."
        out.error(summary, f"correct each problem, then run {check} again.")
    raise typer.Exit(ExitCode.CONFIG)


def validate_command(out: Console, config: ConfigOption = None) -> None:
    loaded = load(out, config)
    file = shown(loaded.file)
    agents = len(loaded.config.agents)
    kind = loaded.config.engine.kind
    if out.json_mode:
        out.json({"ok": True, "file": file, "problems": [], "agents": agents, "engine": kind})
        return
    counted = f"{agents} agent{'' if agents == 1 else 's'}"
    out.item(tone_item(ToneName.GO, file, title=f"{counted}, engine {kind}"))
    out.summary(f"{file} is valid.")
