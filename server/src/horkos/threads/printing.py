"""Message text printed in a terminal, so that no text in the ledger can drive it.

The CLI prints text only from the ledger, which only horkos.threads writes, and its rules refuse
every control and bidi character. Even so, a ledger written by anything else must not reach the
terminal raw: an ESC (U+001B) or a C1 control starts an ECMA-48 sequence that can move the
cursor, rewrite the screen, set the window title or write the clipboard, and a bidi control
reorders what's shown. So the printer re-checks every character, and shows each one the rules
refuse, and the line separators U+2028 and U+2029, as its code point in brackets: [U+001B].
Nothing is removed silently. Tab and the line breaks between lines stay. Sources: horkos.text_rules.

A file's name is text a person typed too, so print_files shows each through the same rule: under
a message's text, one line per file it attaches, "↳ F-1042  shot.png  ·  image, 48.2 KiB", or
"↳ F-1042  (no record)" for a seq no record names, in a ledger changed by hand.
"""

from horkos.files.describe import size_words
from horkos.files.model import FileBook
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


def print_files(out: Console, seqs: list[int], book: FileBook) -> None:
    """A line for each file `seqs` names, indented like the text. Nothing with --json or
    --quiet."""
    if out.json_mode or out.settings.quiet:
        return
    arrow, dot = ("->", "|") if out.ascii() else ("\u21b3", "\u00b7")
    for seq in seqs:
        if (record := book.record(seq)) is None:
            out.emit(f"{INDENT}{arrow} {book.prefix}-{seq}  (no record)")
            continue
        size = size_words(record.size)
        out.emit(f"{INDENT}{arrow} {record.id}  {shown(record.name)}  {dot}  {record.kind}, {size}")
