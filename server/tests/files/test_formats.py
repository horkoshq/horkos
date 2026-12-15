"""Telling a file's format from its bytes: each signature at its exact bytes and one short, text
that starts like a signature, the formats refused with their own words, and UTF-8 checked across
chunks."""

import pytest

from horkos.files import Format, tell
from horkos.files.formats import HEAD, TEXT, TextCheck

KEEPS = "isn't a format Horkos keeps"


def told(*chunks: bytes) -> Format | tuple[str, str]:
    """The format of the file made of `chunks`, fed in that order."""
    text = TextCheck()
    for chunk in chunks:
        text.feed(chunk)
    text.feed(b"", final=True)
    return tell(b"".join(chunks)[:HEAD], text)


EXACT = [
    (b"\x89PNG\r\n\x1a\n", "PNG", "image/png"),
    (b"\xff\xd8\xff", "JPEG", "image/jpeg"),
    (b"GIF87a", "GIF", "image/gif"),
    (b"GIF89a", "GIF", "image/gif"),
    (b"RIFF\x24\x00\x00\x00WEBPVP", "WebP", "image/webp"),
    (b"%PDF-", "PDF", "application/pdf"),
]


@pytest.mark.parametrize(("head", "name", "media"), EXACT)
def test_each_signature_at_its_exact_bytes(head: bytes, name: str, media: str) -> None:
    """The danger: a real image or PDF refused, or kept as another type."""
    found = told(head)
    assert isinstance(found, Format)
    assert (found.name, found.media_type) == (name, media)
    assert told(head[:3], head[3:] + b"\0" * 40) == found  # Split, and with bytes after.


@pytest.mark.parametrize(("head", "name", "media"), EXACT)
def test_one_byte_short_of_a_signature_is_not_that_format(
    head: bytes, name: str, media: str
) -> None:
    """The danger: a file called a PNG on less than the PNG signature."""
    found = told(head[:-1])
    assert not isinstance(found, Format) or found is TEXT


STARTS_LIKE = [b"%PDF is how a PDF starts\n", b"GIF89 is a format\n", b"RIFF and WEBP\n", b"PNG\n"]


@pytest.mark.parametrize("text", STARTS_LIKE)
def test_text_that_starts_like_a_signature_is_text(text: bytes) -> None:
    """The danger: notes about a format refused for being called that format."""
    assert told(text) is TEXT


def test_a_signature_wins_over_text() -> None:
    """GIF89a followed by text is valid UTF-8, but it's a GIF, never text."""
    found = told(b"GIF89a and then plain words\n")
    assert isinstance(found, Format)
    assert found.kind == "image"


@pytest.mark.parametrize(
    ("data", "seen"),
    [
        (b"PK\x03\x04\x14\x00\x00\x00" + b"\0" * 30, "looks like a ZIP archive"),
        (b"MZ\x90\x00\x03\x00\x00\x00" + b"\0" * 30, "looks like a program"),
        (b"\x7fELF\x02\x01\x01\x00" + b"\0" * 30, "looks like a program"),
        ('<svg xmlns="http://www.w3.org/2000/svg"/>'.encode("utf-16"), KEEPS),
        (b"<html><script>\x1b]0;owned\x07</script>", f"{KEEPS}: it holds U+001B, a control "
         "character, on line 1, which plain text can't hold"),
        ("Café crème\n".encode("latin-1"), "is text that isn't UTF-8"),
    ],
)  # fmt: skip
def test_formats_horkos_doesnt_keep_are_refused_saying_what_they_look_like(
    data: bytes, seen: str
) -> None:
    """The danger: a program, an archive or a page a browser would run, kept; or a refusal that
    doesn't say why. ZIP, a Windows and a Linux program, SVG in UTF-16, HTML with an escape, and
    Latin-1 text, each with its own words."""
    found = told(data)
    assert isinstance(found, tuple)
    assert found[0] == seen


PAGES = [b"<!DOCTYPE html><script>alert(1)</script>\n", b'<svg xmlns="x"><script/></svg>']


@pytest.mark.parametrize("page", PAGES)
def test_html_and_svg_in_plain_utf8_are_only_ever_plain_text(page: bytes) -> None:
    """The danger: a page kept as text/html or image/svg+xml, which a browser would run."""
    found = told(page)
    assert found is TEXT
    assert TEXT.media_type == "text/plain; charset=utf-8"


@pytest.mark.parametrize(
    "chunks",
    [
        ("﻿notes\n".encode(),),  # A BOM.
        (b"\xef", b"\xbb\xbfnotes\n"),  # A BOM cut across two chunks.
        (b"Caf\xc3", b"\xa9 \xe2\x98", b"\x95\n"),  # é and ☕ cut across chunks.
        (b"a,b\r\nc,d\r\n", b"\fpage two\n", b"\ttabbed\n"),
    ],
)
def test_utf8_text_is_text_however_it_arrives(chunks: tuple[bytes, ...]) -> None:
    """The danger: real text refused because a character was cut between two chunks."""
    assert told(*chunks) is TEXT


def test_a_character_cut_at_the_very_end_is_not_text() -> None:
    """The decoder holds a cut sequence until final=True: then it isn't UTF-8."""
    assert told("café".encode()[:-1]) == ("is text that isn't UTF-8", "save it as UTF-8 and "
                                          "send it again, or ")  # fmt: skip


@pytest.mark.parametrize(
    ("chunks", "named"),
    [
        ((b"one\ntwo\x00",), "U+0000, a control character, on line 2"),
        ((b"one\n", b"two\n", b"\x1b[2J"), "U+001B, a control character, on line 3"),
        ((b"a\n\n", "exe.\u202egnp\n".encode()), "U+202E, a bidirectional control, on line 3"),
    ],
)
def test_a_refused_character_is_named_with_its_line(chunks: tuple[bytes, ...], named: str) -> None:
    """The danger: an escape that rewrites a terminal, or a bidi override, kept as text."""
    found = told(*chunks)
    assert isinstance(found, tuple)
    assert found == (f"{KEEPS}: it holds {named}, which plain text can't hold", "remove it, or ")
