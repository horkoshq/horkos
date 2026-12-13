"""horkos sample create and horkos sample manifest: build Acme Platform, the made-up project repo.

`create` is for people: a safe, made-up project to try Horkos on, and to demo it. It prints the
folder, the branches and the situations, or the manifest with --json. `manifest` is for tools:
it builds into a temporary folder and prints or writes the manifest only, which is how the golden
file server/tests/data/sample_repo_manifest.json is written (`just sample-manifest`).
"""

import dataclasses
import json
import tempfile
from pathlib import Path
from typing import Annotated

import typer

from horkos.output import TRY_AND_TEST, Console, Item, ToneName, command, new_app, tone_item
from horkos.sample import Manifest, SampleError, Situation, build_sample_repo
from horkos.sample.manifest import BRANCHES

sample_app = new_app(
    "sample",
    "Build Acme Platform, a made-up project repo with a known history, to try Horkos on.",
    no_args_is_help=True,
)

FolderArgument = Annotated[
    Path, typer.Argument(help="A new or empty folder to build it in.", show_default=False)
]
OutputOption = Annotated[
    Path | None,
    typer.Option(
        "--output",
        help="Write the manifest to this file instead of printing it.",
        show_default=False,
    ),
]


SituationsOption = Annotated[
    Path | None,
    typer.Option(
        "--situations",
        help="Also write the situations as a Markdown table to this file: the docs site's "
        "sample repo page includes it.",
        show_default=False,
    ),
]

SITUATIONS_HEADER = (
    "<!-- Written by `horkos sample manifest --situations` from the sample repo's story in "
    "server/src/horkos/sample/history.py. Don't edit it: run `just sample-manifest`. -->"
)


def _build(out: Console, folder: Path) -> Manifest:
    """Build into `folder`, or print the error and its fixes and exit with its code."""
    try:
        return build_sample_repo(folder)
    except SampleError as error:
        out.fail(error.what, list(error.fix), error.exit_code, error_code=error.code)


def manifest_text(manifest: Manifest) -> str:
    """The manifest as JSON text: two-space indents, ASCII only, ending in a line break."""
    return json.dumps(manifest.to_json(), indent=2, ensure_ascii=True) + "\n"


def situation_item(situation: Situation) -> Item:
    """A situation as a line: its name and description, and under it the refs it compares."""
    before = situation.before or "no earlier review"
    compared = f"{before.removeprefix(BRANCHES)} -> {situation.after.removeprefix(BRANCHES)}"
    item = tone_item(ToneName.INFO, situation.name, title=situation.description)
    return dataclasses.replace(item, details=(compared,))


def situations_table(manifest: Manifest) -> str:
    """The situations as a Markdown table, for docs/reference/sample-repo.md to include."""
    rows = [
        SITUATIONS_HEADER,
        "",
        "| Situation | What it shows | Before | After |",
        "| --- | --- | --- | --- |",
    ]
    for situation in manifest.situations:
        before = f"`{situation.before.removeprefix(BRANCHES)}`" if situation.before else "none"
        after = f"`{situation.after.removeprefix(BRANCHES)}`"
        rows.append(f"| `{situation.name}` | {situation.description} | {before} | {after} |")
    return "\n".join(rows) + "\n"


def _write(file: Path, text: str) -> None:
    """Write `text` as UTF-8 with LF line endings, making the folder. Bytes, not text mode:
    text mode on Windows writes CRLF, and the file would differ from the committed one."""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(text.encode("utf-8"))


def create_command(out: Console, folder: FolderArgument) -> None:
    """Build the sample repo into `folder` and show what it holds."""
    manifest = _build(out, folder)
    if out.json_mode:
        out.json(manifest.to_json())
        return
    out.facts([("Folder", str(folder.resolve()))])
    out.heading("Branches")
    out.items(
        [
            tone_item(ToneName.NEUTRAL, branch, manifest.sha(BRANCHES + branch)[:9])
            for branch in manifest.branches
        ]
    )
    out.heading("Situations")
    out.items([situation_item(situation) for situation in manifest.situations])
    out.summary(
        f"Built Acme Platform: {len(manifest.branches)} branches and "
        f"{len(manifest.situations)} situations.",
        f"git -C {folder} log --graph --oneline --all",
        "to see its history",
    )


def manifest_command(
    out: Console, output: OutputOption = None, situations: SituationsOption = None
) -> None:
    """Build the sample repo into a temporary folder and print or write its manifest."""
    with tempfile.TemporaryDirectory(prefix="horkos-sample-") as temporary:
        manifest = _build(out, Path(temporary) / "acme")
    if situations is not None:
        _write(situations, situations_table(manifest))
    if output is None:
        out.emit(manifest_text(manifest).removesuffix("\n"))
        return
    _write(output, manifest_text(manifest))
    written = " and ".join(str(path) for path in (output, situations) if path is not None)
    out.finish(ok=True, summary=f"Wrote {written}.")


command(
    sample_app,
    "create",
    help="Build Acme Platform, a made-up project repo, into a new or empty folder, and print its "
    "branches and the situations they show. Every run makes the same files, commits, tags and "
    "signatures, with the same SHAs, on every system. Needs git 2.34 or later and ssh-keygen. "
    "With --json, prints the manifest: every ref and its SHA, each branch's tree, and the "
    "situations.",
    group=TRY_AND_TEST,
    description="Create a made-up project repo to try Horkos on",
    usage="horkos sample create <path>",
)(create_command)

command(
    sample_app,
    "manifest",
    help="Build the sample repo into a temporary folder and print its manifest as JSON, or write "
    "it with --output, and the situations table with --situations. `just sample-manifest` "
    "writes the golden file the tests compare against, and the docs site's table.",
)(manifest_command)
