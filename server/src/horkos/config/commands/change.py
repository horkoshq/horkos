"""The flow horkos config set and unset share: name the setting, plan the change, show it, ask,
then apply it through the config writer."""

import os
from collections.abc import Callable
from pathlib import Path

from horkos.config import (
    ConfigLoadError,
    Edit,
    EditError,
    KeyFacts,
    KeyPath,
    WriteError,
    apply_plan,
    config_facts,
    find_config,
    plan_change,
)
from horkos.config.commands.key_names import facts_for, fail_unknown_key
from horkos.config.commands.validate import show_problems, shown
from horkos.config.commands.writing import ask, list_problems, stop
from horkos.output import Console, ExitCode, JsonValue


def setting(out: Console, key: str) -> tuple[KeyPath, KeyFacts]:
    """The key path `key` names, and what the models say about it, or about the list or the
    sections by name it's an item of. Exit 2 for a key horkos.yaml can't hold, naming the
    closest one."""
    facts = config_facts()
    try:
        path = KeyPath.parse(key)
    except ValueError:
        fail_unknown_key(out, key, facts)
    return path, facts_for(out, key, facts)


def edit_or_fail(out: Console, make: Callable[[], Edit]) -> Edit:
    """The edit `make` makes, or exit 2 with the reason when that edit can never be made, such
    as a change to version."""
    try:
        return make()
    except EditError as error:
        out.fail(str(error), (), ExitCode.USAGE)


type Summary = Callable[[str], str]
"""The closing line, given the file's name as shown."""


def change(
    out: Console, config: Path | None, edit: Edit, yes: bool, *, done: Summary, unchanged: Summary
) -> None:
    """Plan `edit`, show its diff and any problems, ask, then write it. `done` ends the output
    when it was written, and `unchanged` when there was nothing to write."""
    try:
        file = find_config(config, environ=os.environ, cwd=Path.cwd())
        plan = plan_change(file, (edit,))
    except ConfigLoadError as error:
        show_problems(out, error)
    name = shown(plan.config_file)
    result: dict[str, JsonValue] = {
        "ok": True,
        "file": name,
        "edits": [edit.to_json() for edit in plan.edits],
        "diff": plan.diff,
        "problems": [],
        "applied": False,
    }
    if plan.ok and plan.unchanged:
        _end(out, result, unchanged(name))
        return
    if plan.diff:
        out.diff(plan.diff)
    if not plan.ok:
        result["problems"] = list_problems(out, plan.problems)
        count = f"{len(plan.problems)} problem{'' if len(plan.problems) == 1 else 's'}"
        what = f"with this change, {name} has {count}, so nothing was written."
        fix = "correct each problem, then run the command again."
        stop(out, result, what, fix, ExitCode.CONFIG)
    if not yes:
        declined = f"Nothing was written: {name} is unchanged."
        ask(out, result, f"Apply this change to {name}?", declined)
    try:
        apply_plan(plan)
    except WriteError as error:
        stop(out, result, error.message, error.fix, ExitCode.FAILED)
    _end(out, result | {"applied": True}, done(name))


def _end(out: Console, result: dict[str, JsonValue], summary: str) -> None:
    if out.json_mode:
        out.json(result)
    else:
        out.summary(summary)
