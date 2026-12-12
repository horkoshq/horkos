"""The home screen a bare `horkos` prints.

Source: design/guidelines/05-terminal-and-cli.md, "CLI banner" and "Home screen". Top to bottom,
each block separated by one blank line and every line indented by a 3-space margin: the banner,
the version and tagline, the context lines, the command groups, and the closing line.

The banner is the only brand art the CLI prints. It shows only when standard output is a terminal,
never in a pipe, with `--json` or `--quiet`, or with `HORKOS_NO_BANNER` set; the rest of the screen
still prints. Only the seal, every `@`, takes colour. The screen is one write: no cursor movement,
no clearing, no animation.
"""

import re
import textwrap
from collections.abc import Mapping, Sequence

from horkos.output.commands import HomeCommand, home_groups
from horkos.output.console import Console, JsonValue
from horkos.output.context import ContextValue, resolve
from horkos.output.states import data_text
from horkos.output.terminal import clean, is_tty, terminal_width
from horkos.output.tones import DIM, TONES, ToneName, paint, tone_codes

TAGLINE = "Every verdict is bound to the commit it was sworn on."
CLOSING = "Run horkos <command> --help for details."
NO_BANNER_VARIABLE = "HORKOS_NO_BANNER"

MARGIN = "   "
MAX_WIDTH = 80
FULL_BANNER_WIDTH = 80
ART_WIDTH = 24
COMMAND_INDENT = "  "
COMMAND_GAP = 3
LABEL_GAP = 3
# Below this many columns for a description, it goes on the lines under its command instead.
MIN_DESCRIPTION = 20
DESCRIPTION_INDENT = "    "


def banner_lines(width: int) -> list[str]:
    """The banner for a terminal `width` columns wide: full, compact, or none below 24."""
    if width >= FULL_BANNER_WIDTH:
        return data_text("banner.txt").splitlines()
    if width >= ART_WIDTH:
        return data_text("banner-compact.txt").splitlines()
    return []


def _seal(line: str, color: bool) -> str:
    """Colour every `@` in the accent, and nothing else."""
    if not color:
        return line
    accent = tone_codes(TONES[ToneName.ACCENT])
    return re.sub("@+", lambda match: paint(match.group(), accent), line)


def _wrap(text: str, width: int) -> list[str]:
    """Wrap at a word. A word longer than the width stays whole."""
    lines = textwrap.wrap(text, max(width, 1), break_long_words=False, break_on_hyphens=False)
    return lines or [""]


def _context_block(context: Sequence[tuple[str, ContextValue]], color: bool) -> list[str]:
    width = max(len(clean(label)) for label, _ in context) + LABEL_GAP
    lines: list[str] = []
    for label, value in context:
        name = clean(label)
        codes = tone_codes(TONES[value.tone]) if value.tone is not None else ()
        shown = paint(clean(value.text), codes) if color else clean(value.text)
        lines.append((paint(name, (DIM,)) if color else name) + " " * (width - len(name)) + shown)
    return lines


def _groups_block(
    groups: Sequence[tuple[str, Sequence[HomeCommand]]], text_width: int, color: bool
) -> list[str]:
    pad = max(len(entry.usage) for _, entries in groups for entry in entries) + COMMAND_GAP
    start = len(COMMAND_INDENT) + pad
    room = text_width - start
    accent = tone_codes(TONES[ToneName.ACCENT]) if color else ()
    lines: list[str] = []
    for name, entries in groups:
        lines.append(name)
        for entry in entries:
            usage = paint(entry.usage, accent)
            if room >= MIN_DESCRIPTION:
                first, *rest = _wrap(entry.description, room)
                lines.append(f"{COMMAND_INDENT}{usage}{' ' * (pad - len(entry.usage))}{first}")
                lines.extend(" " * start + line for line in rest)
            else:
                lines.append(f"{COMMAND_INDENT}{usage}")
                wrapped = _wrap(entry.description, text_width - len(DESCRIPTION_INDENT))
                lines.extend(DESCRIPTION_INDENT + line for line in wrapped)
    return lines


def render(
    version: str,
    *,
    width: int,
    art: bool,
    color: bool,
    context: Sequence[tuple[str, ContextValue]] = (),
    groups: Sequence[tuple[str, Sequence[HomeCommand]]] = (),
) -> str:
    """Return the home screen for a terminal `width` columns wide, ending in a line break."""
    text_width = min(width, MAX_WIDTH) - len(MARGIN)
    blocks: list[list[str]] = []
    banner = banner_lines(width) if art else []
    if banner:
        blocks.append([_seal(line, color) for line in banner])
    blocks.append([f"horkos {version}", *_wrap(TAGLINE, text_width)])
    if context:
        blocks.append(_context_block(context, color))
    if groups:
        blocks.append(_groups_block(groups, text_width, color))
    blocks.append(_wrap(CLOSING, text_width))
    lines = [MARGIN + line if line else "" for block in blocks for line in [*block, ""]][:-1]
    # A blank line sets the banner off from the prompt above it, as in the design system.
    return "\n".join(([""] if banner else []) + lines) + "\n"


def home_document(
    version: str,
    context: Sequence[tuple[str, ContextValue]],
    groups: Sequence[tuple[str, Sequence[HomeCommand]]],
) -> dict[str, JsonValue]:
    """The home screen as data, for `horkos --json`."""
    return {
        "version": version,
        "tagline": TAGLINE,
        "context": [
            {"label": label, "value": value.text, "tone": value.tone.value if value.tone else None}
            for label, value in context
        ],
        "groups": [
            {
                "name": name,
                "commands": [
                    {"command": entry.usage, "description": entry.description} for entry in entries
                ],
            }
            for name, entries in groups
        ],
    }


def show_home(out: Console, version: str, environ: Mapping[str, str]) -> None:
    """Print the home screen, or its JSON with `--json`, in one write."""
    context = resolve()
    groups = home_groups()
    if out.json_mode:
        out.json(home_document(version, context, groups))
        return
    art = is_tty(out.stdout) and not out.settings.quiet and NO_BANNER_VARIABLE not in environ
    screen = render(
        version,
        width=terminal_width(out.stdout, environ),
        art=art,
        color=out.color(),
        context=context,
        groups=groups,
    )
    out.emit(screen.removesuffix("\n"))
