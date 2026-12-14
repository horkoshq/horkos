"""horkos repos: the list of repos with each one's status, and horkos repos check.

Both inspect every repo read-only and offline. The list shows one table, marks the default, and
gives each warning and problem under it with its fix. check exits 1 on a problem, and with
--strict on a warning too, for CI; horkos doctor (P1.16-2) will run it. add and remove, which
change horkos.yaml, are in horkos.repos.changes.
"""

from typing import Annotated

import typer

from horkos.config import LoadedConfig
from horkos.config.commands import ConfigOption, load, shown
from horkos.output import (
    AsciiOption,
    ColorOption,
    Console,
    Item,
    JsonOption,
    QuietOption,
    ToneName,
    merge_settings,
    new_app,
    store_settings,
    tone_item,
)
from horkos.output.commands import stored_settings
from horkos.output.tones import TONES
from horkos.repos.checks import Finding
from horkos.repos.inspect import RepoFacts, inspect_all
from horkos.repos.registry import RepoRegistry

repos_app = new_app(
    "repos",
    "List the repositories the room works in and check each one: its folder, remote and push "
    "branch. Add or remove one in horkos.yaml.",
)

TONE = {"ok": ToneName.GO, "warning": ToneName.ATTENTION, "problem": ToneName.DANGER}
HEADER = ["id", "path", "github", "push branch", "review", "status"]

StrictOption = Annotated[
    bool, typer.Option("--strict", help="Fail on a warning too, not only on a problem: for CI.")
]


@repos_app.callback(invoke_without_command=True)
def repos_command(
    ctx: typer.Context,
    config: ConfigOption = None,
    color: ColorOption = None,
    ascii_flag: AsciiOption = False,
    json_flag: JsonOption = False,
    quiet: QuietOption = False,
) -> None:
    """List the repos, the default first, with each one's push branch, review mode and status."""
    settings = merge_settings(stored_settings(ctx), color, ascii_flag, json_flag, quiet)
    store_settings(ctx, settings)
    if ctx.invoked_subcommand is None:
        list_command(Console(settings, command="repos"), config)


def read(out: Console, config: ConfigOption) -> tuple[LoadedConfig, RepoRegistry, list[RepoFacts]]:
    loaded = load(out, config)
    registry = RepoRegistry.from_config(loaded)
    return loaded, registry, inspect_all(registry)


def list_command(out: Console, config: ConfigOption = None) -> None:
    loaded, registry, facts = read(out, config)
    if out.json_mode:
        out.json({"command": "horkos repos", "ok": True, "file": shown(loaded.file),
                  "repos": registry.describe(facts)})  # fmt: skip
        return
    out.facts([HEADER, *(_row(out, each) for each in facts)])
    notes = [item for each in facts for item in finding_items(each, ok=False)]
    if notes:
        out.heading("Warnings and problems")
        out.items(notes)
    out.summary(_counts(facts) + f" The default is {registry.default.id}.")


def _row(out: Console, facts: RepoFacts) -> list[str]:
    repo = facts.repo
    branch = facts.push_branch or "unknown"
    if facts.push_branch_source == "remote default":
        branch += " (remote default)"
    worst = next((each for each in facts.findings if each.status == facts.status), None)
    status = "ok"
    if worst is not None and facts.status != "ok":
        status = f"{out.symbol(TONES[TONE[facts.status]])} {worst.short}"
    name = f"{repo.id} (default)" if repo.is_default else repo.id
    return [name, repo.shown, repo.github or "-", branch, repo.review, status]


def finding_items(facts: RepoFacts, *, ok: bool) -> list[Item]:
    """An item per warning and problem, with its fix under it; with `ok`, one for a repo with
    none."""
    found = [each for each in facts.findings if each.status != "ok"]
    if not found:
        return [_ok_item(facts)] if ok else []
    return [_item(facts, each) for each in found]


def _ok_item(facts: RepoFacts) -> Item:
    return tone_item(ToneName.GO, facts.repo.id, title=facts.repo.shown, repo=facts.repo.id,
                     status="ok")  # fmt: skip


def _item(facts: RepoFacts, finding: Finding) -> Item:
    item = tone_item(TONE[finding.status], facts.repo.id, title=finding.message,
                     repo=facts.repo.id, check=finding.check, status=finding.status,
                     fix=finding.fix)  # fmt: skip
    return Item(item.tone, item.cells, item.title, (f"fix: {finding.fix}",), data=item.data)


def _counts(facts: list[RepoFacts]) -> str:
    problems = sum(len(each.problems) for each in facts)
    warnings = sum(len(each.warnings) for each in facts)
    repos = f"{len(facts)} repo{'' if len(facts) == 1 else 's'}"
    if not problems and not warnings:
        return f"{repos}, all ok."
    return f"{repos}: {_count(problems, 'problem')}, {_count(warnings, 'warning')}."


def _count(number: int, word: str) -> str:
    return f"{'no' if number == 0 else number} {word}{'' if number == 1 else 's'}"


def check_command(out: Console, config: ConfigOption = None, strict: StrictOption = False) -> None:
    _, registry, facts = read(out, config)
    out.items([item for each in facts for item in finding_items(each, ok=True)])
    problems = sum(len(each.problems) for each in facts)
    warnings = sum(len(each.warnings) for each in facts)
    failed = problems > 0 or (strict and warnings > 0)
    fix = "correct each one as its fix: line says, then run horkos repos check again."
    out.finish(ok=not failed, summary=_counts(facts), fix=fix,
               extra={"strict": strict, "repos": registry.describe(facts)})  # fmt: skip
