"""Telling a file's format from its bytes, never from its name or what the sender claims.

A file is the first format in SIGNATURES whose pattern its first bytes match, where each byte,
masked, must equal the pattern's: the byte patterns and masks of the WHATWG MIME Sniffing
Standard, so signatures win over text and a PNG is never called text. With none, it's text when
the whole file is strict UTF-8, with an optional BOM, and holds no character horkos.text_rules
refuses, keeping tab, newline, carriage return and form feed, as text files use them: no NUL, no
other control character, and no bidirectional control. Plain text, Markdown, JSON, YAML, CSV,
logs and source code are all text. Anything else is refused, saying what it looks like.

HTML and SVG are refused unless they're plain UTF-8 text with no refused character; then they're
kept as text/plain, never text/html or image/svg+xml, and served only as downloads (P1.3-6c).
Horkos never stores anything a browser would run.

What this doesn't do: decode or validate a whole image or PDF. A file that starts with a PNG
signature is stored as image/png even if the rest is damaged, or is also another format (a
polyglot). That's safe because files are always served as downloads, with nosniff and a sandbox
policy (P1.3-6c).

Sources, checked 14 Dec 2026:
- the WHATWG MIME Sniffing Standard, last updated 2 Dec 2026 (https://mimesniff.spec.whatwg.org/):
  6.1, the image type patterns for PNG, JPEG, GIF87a, GIF89a and WebP; 7.1, the PDF pattern; 6.4,
  ZIP's pattern; and 3, binary data bytes, which tell text that isn't UTF-8 from other bytes;
- PNG: W3C PNG Specification, Third Edition (REC-png-3-20250624), 5.2, 89 50 4E 47 0D 0A 1A 0A;
- JPEG: ITU-T T.81 (JPEG) and JFIF, the SOI marker FF D8 then the FF of the next marker;
- GIF: the GIF89a specification (https://www.w3.org/Graphics/GIF/spec-gif89a.txt), 17, "GIF"
  then the version 87a or 89a;
- WebP: RFC 9649, 2.4, RIFF, the size, WEBP; 2.5 to 2.7, then the chunk VP8, VP8L or VP8X. The
  WHATWG pattern takes the VP of that chunk too, so WebP's signature is 14 bytes;
- PDF: ISO 32000-2, 7.5.2, the header %PDF- and a version; the WHATWG pattern 25 50 44 46 2D;
- programs: MZ, the DOS header every Windows program starts with, and 7F E L F, ELF's identity;
- the incremental decoder: https://docs.python.org/3.12/library/codecs.html, "If final is true
  the decoder must decode the input completely", so a sequence cut between two chunks is held
  until the next, and one cut at the end raises only with final=True; utf-8-sig skips a BOM;
- the Unicode Character Encoding Stability Policy (https://www.unicode.org/policies/
  stability_policy.html): the set of Cc characters never changes, so REFUSED is built once.
"""

import codecs
import re
from dataclasses import dataclass

from horkos.config import FileKind
from horkos.text_rules import BIDI_CONTROLS, code_point, is_refused, kind_of

HEAD = 16
"""How many first bytes an upload keeps to tell the format: more than the longest signature."""
KEPT = "\t\n\r\f"
"""The control characters a text file keeps."""
REFUSED = re.compile("[" + "".join(re.escape(chr(c)) for c in range(0xA0) if is_refused(chr(c),
                     KEPT)) + "".join(sorted(BIDI_CONTROLS)) + "]")  # fmt: skip
"""Every character horkos.text_rules refuses, but KEPT: Cc is U+0000 to U+001F and U+007F to
U+009F. One search finds the first in a chunk, where a loop over each character would be slow."""
BINARY = bytes([*range(0x09), 0x0B, *range(0x0E, 0x1B), *range(0x1C, 0x20)])
"""The WHATWG's binary data bytes: no text in any encoding a person types holds one."""


@dataclass(frozen=True, slots=True)
class Format:
    """One format Horkos keeps: its name, kind, media type and the name endings it must have."""

    name: str
    kind: FileKind
    media_type: str
    endings: tuple[str, ...] = ()
    """The endings an image's or a PDF's name must have, in lower case. Empty for text."""


PNG = Format("PNG", "image", "image/png", (".png",))
GIF = Format("GIF", "image", "image/gif", (".gif",))
SIGNATURES: tuple[tuple[bytes, bytes, Format], ...] = tuple(
    (bytes.fromhex(pattern), bytes.fromhex(mask), found)
    for pattern, mask, found in (
        ("89 50 4E 47 0D 0A 1A 0A", "FF FF FF FF FF FF FF FF", PNG),
        ("FF D8 FF", "FF FF FF", Format("JPEG", "image", "image/jpeg", (".jpg", ".jpeg"))),
        ("47 49 46 38 37 61", "FF FF FF FF FF FF", GIF),
        ("47 49 46 38 39 61", "FF FF FF FF FF FF", GIF),
        ("52 49 46 46 00 00 00 00 57 45 42 50 56 50", "FF FF FF FF 00 00 00 00 FF FF FF FF FF FF",
         Format("WebP", "image", "image/webp", (".webp",))),
        ("25 50 44 46 2D", "FF FF FF FF FF", Format("PDF", "pdf", "application/pdf", (".pdf",))),
    )
)  # fmt: skip
"""Each pattern, its mask and its format, as the WHATWG tables print them."""
TEXT = Format("UTF-8 text", "text", "text/plain; charset=utf-8")
LOOKS_LIKE = ((b"PK\x03\x04", "looks like a ZIP archive"), (b"MZ", "looks like a program"),
              (b"\x7fELF", "looks like a program"))  # fmt: skip
"""Formats Horkos never keeps, named so a refusal says what it saw."""


class TextCheck:
    """Whether the bytes fed so far, in chunks of any size, are still text. It never refuses: a
    file that isn't text may still be a PNG. Feed the last chunk, or b"", with final=True."""

    def __init__(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
        self.utf8 = True
        """False once the bytes aren't strict UTF-8, a sequence cut at the end included."""
        self.refused: tuple[str, int] | None = None
        """The first refused character and its line, once there's one."""
        self._line = 1

    def feed(self, chunk: bytes, final: bool = False) -> None:
        if not self.utf8:
            return
        try:
            text = self._decoder.decode(chunk, final)
        except UnicodeDecodeError:
            self.utf8 = False
            return
        if self.refused is None:
            found = REFUSED.search(text)
            end = len(text) if found is None else found.start()
            self._line += text.count("\n", 0, end)
            self.refused = None if found is None else (found.group(), self._line)

    def problem(self, head: bytes) -> tuple[str, str] | None:
        """What the file looks like when it isn't text, with a fix to try first, or None."""
        if not self.utf8:
            if any(byte in BINARY for byte in head):
                return "isn't a format Horkos keeps", ""
            return "is text that isn't UTF-8", "save it as UTF-8 and send it again, or "
        if self.refused is not None:
            char, line = self.refused
            return (f"isn't a format Horkos keeps: it holds {code_point(char)}, {kind_of(char)}, "
                    f"on line {line}, which plain text can't hold"), "remove it, or "  # fmt: skip
        return None


def matches(head: bytes, pattern: bytes, mask: bytes) -> bool:
    """Whether `head` starts with `pattern`, each byte masked first."""
    return len(head) >= len(pattern) and all(
        byte & bits == want for byte, bits, want in zip(head, mask, pattern, strict=False)
    )


def tell(head: bytes, text: TextCheck) -> Format | tuple[str, str]:
    """The format of a file that starts with `head`, whose every byte `text` has checked: a
    signature's, then text's, or what it looks like and a fix to try first."""
    for pattern, mask, found in SIGNATURES:
        if matches(head, pattern, mask):
            return found
    if (problem := text.problem(head)) is None:
        return TEXT
    for start, seen in LOOKS_LIKE:
        if head.startswith(start):
            return seen, ""
    return problem
