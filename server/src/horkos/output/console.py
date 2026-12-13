"""The writers every `horkos` command prints with.

Source: design/guidelines/05-terminal-and-cli.md, "Layout". Nothing outside `horkos.output` styles
output by hand: commands describe what to print, and the console decides on symbols, colour and
layout. Every piece of text a writer is given is cleaned of control characters first, because file
names, package names and command output come from outside.

With `--json`, the text writers print nothing. Items and the summary are collected instead, and
`finish` prints them as one JSON document.
"""

import json
import os
import sys
import textwrap
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import NoReturn, TextIO

import typer

from horkos.output.exit_codes import ExitCode
from horkos.output.failures import failure_id
from horkos.output.states import State
from horkos.output.terminal import (
    ColorMode,
    clean,
    terminal_width,
    use_ascii,
    use_color,
    write,
)
from horkos.output.tones import DIM, TONES, Tone, ToneName, paint, tone_codes

# Columns of an item line are separated by spaces only: 3 after the first, 2 after the others.
FIRST_GAP = 3
GAP = 2
SHA_LENGTH = 9
# Below this many columns for the last column of a facts line, it isn't wrapped.
MIN_WRAP = 20

# With --quiet, only the items that need someone's attention are printed.
_QUIET_KEEPS = frozenset({ToneName.DANGER, ToneName.ATTENTION, ToneName.READY})

type JsonValue = str | int | float | bool | Sequence[JsonValue] | Mapping[str, JsonValue] | None


@dataclass(frozen=True, slots=True)
class Settings:
    """The shared output options: `--color`, `--ascii`, `--json` and `--quiet`."""

    color: ColorMode = ColorMode.AUTO
    ascii: bool = False
    json: bool = False
    quiet: bool = False


@dataclass(frozen=True, slots=True)
class Item:
    """One item line: a tone, its columns, a title, and lines shown under it.

    The first column takes the tone's colour, like the symbol. Columns are padded to the longest
    value in the same block. `data` is what `--json` prints for the item, beside its tone.
    """

    tone: Tone
    cells: tuple[str, ...] = ()
    title: str = ""
    details: tuple[str, ...] = ()
    bold: bool = False
    dim: bool = False
    data: Mapping[str, JsonValue] = field(default_factory=dict[str, JsonValue])


def state_item(
    value: State, item_id: str = "", sha: str = "", title: str = "", **data: JsonValue
) -> Item:
    """An item for a state: its label from states.json, an id, a 9-character SHA and a title."""
    cells = tuple(cell for cell in (value.label, item_id, sha[:SHA_LENGTH]) if cell)
    fields: dict[str, JsonValue] = {"group": value.group, "state": value.id}
    fields.update({"id": item_id, "sha": sha} if item_id or sha else {})
    fields.update({"title": title} if title else {})
    return Item(value.tone, cells, title, bold=value.bold, dim=value.dim, data=fields | data)


def tone_item(name: ToneName, *cells: str, title: str = "", **data: JsonValue) -> Item:
    """An item in the tone called `name`, with `cells` as its columns."""
    return Item(TONES[name], tuple(cells), title, data=data)


class Console:
    """Where a command's output goes, and how it looks there."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        command: str = "",
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self.command = command
        self.stdout = stdout or sys.stdout
        self.stderr = stderr or sys.stderr
        self.environ: Mapping[str, str] = os.environ if environ is None else environ
        # With --json, nothing gets colour: not the document, nor the notes on standard error.
        self._color = {
            stream: not self.settings.json and use_color(self.settings.color, stream, self.environ)
            for stream in (self.stdout, self.stderr)
        }
        self._items: list[Item] = []
        self._wrote = False

    # Settings, as each stream sees them.

    def color(self, err: bool = False) -> bool:
        """Whether the stream gets colour."""
        return self._color[self.stderr if err else self.stdout]

    def ascii(self, err: bool = False) -> bool:
        """Whether symbols print as their ASCII fallback on the stream."""
        return use_ascii(self.settings.ascii, self.stderr if err else self.stdout)

    def width(self, err: bool = False) -> int:
        """The columns to lay out for: the terminal's, then `COLUMNS`, then 80."""
        return terminal_width(self.stderr if err else self.stdout, self.environ)

    @property
    def json_mode(self) -> bool:
        return self.settings.json

    def paint(self, text: str, codes: tuple[str, ...], err: bool = False) -> str:
        """Colour `text` with SGR `codes` when the stream gets colour."""
        return paint(text, codes) if self.color(err) else text

    def accent(self, text: str, err: bool = False) -> str:
        """Text in the accent: paths, commands to run, URLs, ids you can act on."""
        return self.paint(clean(text), tone_codes(TONES[ToneName.ACCENT]), err)

    def symbol(self, value: Tone, err: bool = False) -> str:
        return value.ascii if self.ascii(err) else value.symbol

    # Raw output. Callers pass text the kit composed; outside text must go through `clean`.

    def emit(self, text: str, err: bool = False) -> None:
        """Write `text` and a line break in one write."""
        write(self.stderr if err else self.stdout, f"{text}\n")
        if not err:
            self._wrote = True

    def stream(self, text: str) -> None:
        """Write `text` as it comes, with no line break added: a reply streaming in. Outside
        text, so each line is cleaned, and the line breaks between lines are kept. With
        `--json` or `--quiet`, nothing."""
        if self.json_mode or self.settings.quiet:
            return
        write(self.stdout, "\n".join(clean(line) for line in text.split("\n")))
        self._wrote = True

    # Writers.

    def heading(self, text: str) -> None:
        """A plain heading, with a blank line before it unless it is the first line."""
        if self.json_mode or self.settings.quiet:
            return
        self.emit(f"\n{clean(text)}" if self._wrote else clean(text))

    def items(self, rows: Sequence[Item], err: bool = False) -> None:
        """Item lines, their columns aligned with spaces across `rows`.

        With `--json`, items for standard output are kept for `finish`; notes for standard error
        still print there.
        """
        if self.json_mode and not err:
            self._items.extend(rows)
            return
        if self.settings.quiet:
            rows = [row for row in rows if row.tone.name in _QUIET_KEEPS]
        for line in self.render_items(rows, err):
            self.emit(line, err)

    def item(self, row: Item, err: bool = False) -> None:
        self.items([row], err)

    def render_items(self, rows: Sequence[Item], err: bool = False) -> list[str]:
        """Return the lines for `rows`, without writing them."""
        cleaned = [[clean(cell) for cell in row.cells] for row in rows]
        symbols = [self.symbol(row.tone, err) for row in rows]
        symbol_width = max((len(symbol) for symbol in symbols), default=0)
        widths: list[int] = []
        for cells in cleaned:
            for index, cell in enumerate(cells):
                if index == len(widths):
                    widths.append(0)
                widths[index] = max(widths[index], len(cell))
        lines: list[str] = []
        for row, cells, symbol in zip(rows, cleaned, symbols, strict=True):
            codes = tone_codes(row.tone, bold=row.bold, dim=row.dim)
            text = self.paint(symbol.ljust(symbol_width), codes, err) + " " if symbol_width else ""
            # A row with fewer columns gets empty ones, so every title starts in the same column.
            for index, cell in enumerate(cells + [""] * (len(widths) - len(cells))):
                width = widths[index] + (FIRST_GAP if index == 0 else GAP)
                styled = self.paint(cell, codes, err) if index == 0 else cell
                text += styled + " " * (width - len(cell))
            lines.append((text + clean(row.title)).rstrip())
            indent = " " * (symbol_width + 1 + GAP)
            lines.extend(f"{indent}{clean(detail)}".rstrip() for detail in row.details)
        return lines

    def facts(self, rows: Sequence[Sequence[str]]) -> None:
        """Lines of columns with no symbol, aligned with spaces, the first one dim as a label:
        `Default   8787`. The last column wraps at a word, under its own start, to fit the
        terminal. With `--json`, nothing: the command prints its own document."""
        if self.json_mode:
            return
        cleaned = [[clean(cell) for cell in row] for row in rows]
        count = max((len(row) for row in cleaned), default=0)
        widths = [max(len(row[i]) for row in cleaned if i < len(row)) for i in range(count)]
        width = self.width()
        for row in cleaned:
            text, start = "", 0
            for index, cell in enumerate(row[:-1]):
                pad = widths[index] + (FIRST_GAP if index == 0 else GAP) - len(cell)
                text += (self.paint(cell, (DIM,)) if index == 0 else cell) + " " * pad
                start += len(cell) + pad
            last, room = row[-1], width - start
            wrapped = [last]
            if len(last) > room >= MIN_WRAP:
                wrapped = textwrap.wrap(last, room, break_long_words=False, break_on_hyphens=False)
            self.emit((text + wrapped[0]).rstrip())
            for line in wrapped[1:]:
                self.emit(" " * start + line)

    def diff(self, text: str) -> None:
        """A unified diff: added lines in the go tone, removed lines in the danger tone, the
        rest plain. Outside text, so every line is cleaned. With `--json`, nothing."""
        if self.json_mode:
            return
        for line in (clean(each) for each in text.splitlines()):
            if line.startswith("+") and not line.startswith("+++"):
                line = self.paint(line, tone_codes(TONES[ToneName.GO]))
            elif line.startswith("-") and not line.startswith("---"):
                line = self.paint(line, tone_codes(TONES[ToneName.DANGER]))
            self.emit(line)

    def summary(self, text: str, command: str = "", purpose: str = "") -> None:
        """The one-line summary, and the next command to run when there is one.

        `summary("2 units ready for GO.", "horkos go T-18", "to confirm")` prints
        `2 units ready for GO. Run horkos go T-18 to confirm.`
        """
        if self.json_mode or self.settings.quiet:
            return
        line = clean(text)
        if command:
            line += f" Run {self.accent(command)}{' ' + clean(purpose) if purpose else ''}."
        self.emit(f"\n{line}" if self._wrote else line)

    def error(
        self,
        what: str,
        fix: str | Sequence[str] = (),
        detail: Sequence[str] = (),
        *,
        error_code: str = "",
        error_id: str = "",
    ) -> None:
        """`error: <what happened>` on standard error, each detail line indented by two spaces
        under it, then each fix on a `fix:` line, then the error's code from the catalogue and,
        when it was logged, its id: `code: state.locked · id: 7f3a2c1b`."""
        self.emit(f"error: {clean(what)}", err=True)
        for line in detail:
            self.emit(f"  {clean(line)}", err=True)
        for line in [fix] if isinstance(fix, str) else fix:
            self.emit(f"fix: {clean(line)}", err=True)
        parts = [f"code: {error_code}"] if error_code else []
        parts += [f"id: {self.accent(error_id, err=True)}"] if error_id else []
        if parts:
            self.emit((" | " if self.ascii(err=True) else " · ").join(parts), err=True)

    def fail(
        self,
        what: str,
        fix: str | Sequence[str],
        code: ExitCode = ExitCode.FAILED,
        detail: Sequence[str] = (),
        *,
        error_code: str,
        error_id: str = "",
    ) -> NoReturn:
        """Print the error, its detail lines, its fix, its code and id, then exit with `code`.
        In a logged command, the failure is logged here, once, for its id."""
        error_id = error_id or failure_id(what, list(fix) if not isinstance(fix, str) else fix,
                                          error_code)  # fmt: skip
        self.error(what, fix, detail, error_code=error_code, error_id=error_id)
        raise typer.Exit(code)

    def json(self, document: Mapping[str, JsonValue]) -> None:
        """Print `document` as JSON: ASCII only, so it survives any output encoding."""
        write(self.stdout, json.dumps(document, indent=2, ensure_ascii=True) + "\n")

    def finish(
        self,
        *,
        ok: bool,
        summary: str,
        fix: str | Sequence[str] = (),
        extra: Mapping[str, JsonValue] | None = None,
    ) -> None:
        """End a check: the summary when it passed, or `error:` and `fix:` lines when it failed.

        With `--json`, print the items, the result and the summary as one document instead. Exits
        with 1 when the check failed.
        """
        if self.json_mode:
            fixes = [fix] if isinstance(fix, str) else list(fix)
            document: dict[str, JsonValue] = {
                "command": self.command,
                "ok": ok,
                "items": [{"tone": row.tone.name.value, **row.data} for row in self._items],
                "summary": clean(summary),
            }
            if not ok and fixes:
                document["fix"] = [clean(line) for line in fixes]
            self.json(document | dict(extra or {}))
        elif ok:
            self.summary(summary)
        else:
            self.error(summary, fix)
        if not ok:
            raise typer.Exit(ExitCode.FAILED)
