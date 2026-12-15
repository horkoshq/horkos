"""The names people give their files, and the rule that an image's or a PDF's name says its format.

A name is shown, and used as the download name later (RFC 6266's filename*, so a name in any
script survives: P1.3-6c). It never names a file on disk: a stored file's name is its SHA-256, so
the characters Windows forbids or reserves in a name (horkos.state.paths) never matter here, and
: and ? are allowed. clean_file_name, in this order:
1. NFC, so a decomposed é becomes the one character.
2. Refuse a control character or a bidirectional control (horkos.text_rules), naming its code
   point: a bidi override can make exe.png show as png.exe.
3. Trim whitespace at both ends. Inner spaces stay.
4. Refuse a / or a \\, rather than silently keeping the last part.
5. Refuse an empty name, . and ..
6. Refuse a name longer than files.name_max_chars code points.

Then, once the format is told (horkos.files.formats), check_name: a PNG's name ends in .png, a
JPEG's in .jpg or .jpeg, a GIF's in .gif, a WebP's in .webp and a PDF's in .pdf, in any case. A
name that says one format and holds another is how people are tricked into opening the wrong
thing. A text file's name may end in anything, or have no ending.
"""

from horkos.files.errors import bad_name, name_mismatch
from horkos.files.formats import SIGNATURES, Format
from horkos.text_rules import code_point, kind_of, nfc, refused_character

AGAIN = "send the file again"


def clean_file_name(name: str, max_chars: int) -> str:
    """`name` after the six rules, or FileRefused (files.bad-name) naming the rule it broke."""
    name = nfc(name)
    if (char := refused_character(name, kept="")) is not None:
        raise bad_name(f"The file name holds {code_point(char)}, {kind_of(char)}, which can make "
                       "a name read differently from what it holds.",
                       f"remove it and {AGAIN}.")  # fmt: skip
    name = name.strip()
    if "/" in name or "\\" in name:
        raise bad_name("The file name holds a / or a \\, so it names folders too.",
                       "send the file's name without folders.")  # fmt: skip
    if name in ("", ".", ".."):
        raise bad_name("The file has no name." if not name else f"{name} isn't a file name.",
                       f"give the file a name, such as notes.txt, and {AGAIN}.")  # fmt: skip
    if len(name) > max_chars:
        raise bad_name(
            f"The file name has {len(name)} characters; the most is {max_chars}.",
            f"shorten it to {max_chars} characters or fewer, or raise files.name_max_chars.",
        )
    return name


def ending(name: str) -> str:
    """The name's last ending in lower case, such as .png, or "" for a name with none: .bashrc's
    dot starts its name, not an ending."""
    stem, dot, end = name.rpartition(".")
    return f".{end.lower()}" if dot and stem else ""


def check_name(name: str, found: Format) -> None:
    """Raise FileRefused (files.name-mismatch) when `found` is an image or a PDF whose name
    doesn't end as its format's does."""
    if not found.endings or (end := ending(name)) in found.endings:
        return
    right = name[: len(name) - len(end)] + found.endings[0]
    claimed = next((each.name for *_, each in SIGNATURES if end in each.endings), None)
    if claimed is None:
        raise name_mismatch(f"{name} holds a {found.name}, but its name doesn't end in "
                            f"{found.endings[0]}.", f"rename it {right}.")  # fmt: skip
    raise name_mismatch(f"{name} holds a {found.name}.",
                        f"rename it {right}, or upload the {claimed} you meant.")  # fmt: skip
