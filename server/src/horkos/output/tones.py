"""The tones of `horkos` output: a symbol, an ASCII fallback and an ANSI 16 colour each.

Source: design/guidelines/05-terminal-and-cli.md, "Tones in the terminal". This module is the only
place in the CLI that names a colour or a symbol. Change the table there first, then here.

Only the terminal's own 16 colours are used, so output follows the user's terminal theme. Never
256-colour codes, background colours or blinking.
"""

from dataclasses import dataclass
from enum import StrEnum

# SGR codes. Foreground colours are the ANSI 16 normal colours, 30 to 37.
RESET = "\x1b[0m"
BOLD = "1"
DIM = "2"


class AnsiColor(StrEnum):
    """The ANSI 16 foreground colours the tone table uses, as SGR codes."""

    RED = "31"
    GREEN = "32"
    YELLOW = "33"
    BLUE = "34"
    MAGENTA = "35"
    CYAN = "36"


class ToneName(StrEnum):
    """The tone ids, as states.json names them."""

    GO = "go"
    READY = "ready"
    DANGER = "danger"
    ATTENTION = "attention"
    INFO = "info"
    NEUTRAL = "neutral"
    QUIET = "quiet"
    ACCENT = "accent"


@dataclass(frozen=True, slots=True)
class Tone:
    """One row of the tone table.

    `symbol` and `ascii` are empty for the accent, which has none. `color` is None for the default
    foreground. `dim` is set for the quiet tone, which uses the dim attribute instead of a colour.
    """

    name: ToneName
    symbol: str
    ascii: str
    color: AnsiColor | None
    dim: bool = False


TONES: dict[ToneName, Tone] = {
    tone.name: tone
    for tone in (
        Tone(ToneName.GO, "✓", "[ok]", AnsiColor.GREEN),
        Tone(ToneName.READY, "◎", "[go?]", AnsiColor.MAGENTA),
        Tone(ToneName.DANGER, "✗", "[x]", AnsiColor.RED),
        Tone(ToneName.ATTENTION, "!", "[!]", AnsiColor.YELLOW),
        Tone(ToneName.INFO, "~", "[~]", AnsiColor.BLUE),
        Tone(ToneName.NEUTRAL, "·", "[-]", None),
        Tone(ToneName.QUIET, "·", "[-]", None, dim=True),
        Tone(ToneName.ACCENT, "", "", AnsiColor.CYAN),
    )
}


def tone(name: ToneName | str) -> Tone:
    """Return the tone called `name`. Raises `ValueError` for a name not in the table."""
    return TONES[ToneName(name)]


def sgr(*codes: str) -> str:
    """Return the escape sequence that sets the SGR `codes`, or "" when there are none."""
    return f"\x1b[{';'.join(codes)}m" if codes else ""


def paint(text: str, codes: tuple[str, ...]) -> str:
    """Wrap `text` in the SGR `codes` and a reset. Empty text or no codes stays as it is."""
    if not text or not codes:
        return text
    return f"{sgr(*codes)}{text}{RESET}"


def tone_codes(value: Tone, *, bold: bool = False, dim: bool = False) -> tuple[str, ...]:
    """Return the SGR codes for text in `value`: its colour, then bold or dim when asked."""
    codes: list[str] = []
    if bold:
        codes.append(BOLD)
    if dim or value.dim:
        codes.append(DIM)
    if value.color is not None:
        codes.append(value.color.value)
    return tuple(codes)
