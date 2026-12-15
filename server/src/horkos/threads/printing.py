"""Message text printed in a terminal, so that no text in the ledger can drive it.

The CLI prints text only from the ledger, which only horkos.threads writes, and its rules refuse
every control and bidi character. Even so, a ledger written by anything else must not reach the
terminal raw: an ESC (U+001B) or a C1 control starts an ECMA-48 sequence that can move the
cursor, rewrite the screen, set the window title or write the clipboard, and a bidi control
reorders what's shown. So the printer re-checks every character, and shows each one the rules
refuse, and the line separators U+2028 and U+2029, as its code point in brackets: [U+001B].
Nothing is removed silently. Tab and the line breaks between lines stay. Sources: horkos.text_rules.
"""

from horkos.output import Console
from horkos.text_rules import code_point, is_refused

SEPARATORS = frozenset("\u2028\u2029")
INDENT = "  "


def shown(text: str) -> str:
    """One line of `text` with every refused character as [U+XXXX]."""
    return "".join(f"[{code_point(c)}]" if c in SEPARATORS or is_refused(c, "\t") else c
                   for c in text)  # fmt: skip


def print_text(out: Console, text: str) -> None:
    """`text`, each line indented by two spaces and made safe. Nothing with --json or --quiet."""
    if out.json_mode or out.settings.quiet:
        return
    for line in text.split("\n"):
        out.emit(f"{INDENT}{shown(line)}".rstrip())
