"""File names: each rule in order, and an image's or a PDF's name agreeing with its format."""

import pytest

from horkos.files import FileRefused, check_name, clean_file_name
from horkos.files.formats import SIGNATURES, TEXT

FORMATS = {found.name: found for *_, found in SIGNATURES}


def refused(name: str, max_chars: int = 120) -> tuple[str, str, str]:
    with pytest.raises(FileRefused) as caught:
        clean_file_name(name, max_chars)
    return caught.value.code, caught.value.what, caught.value.fix


@pytest.mark.parametrize(
    ("name", "what"),
    [
        ("exe.\u202egnp", "The file name holds U+202E, a bidirectional control, which can make a "
         "name read differently from what it holds."),
        ("a/\x1b[2J.txt", "The file name holds U+001B, a control character, which can make a name "
         "read differently from what it holds."),
        ("notes\n.txt", "The file name holds U+000A, a control character, which can make a name "
         "read differently from what it holds."),
        ("docs/notes.txt", "The file name holds a / or a \\, so it names folders too."),
        ("C:\\Users\\dana\\notes.txt", "The file name holds a / or a \\, so it names folders too."),
        ("   ", "The file has no name."),
        ("", "The file has no name."),
        (" .. ", ".. isn't a file name."),
        (".", ". isn't a file name."),
        ("x" * 121, "The file name has 121 characters; the most is 120."),
    ],
)  # fmt: skip
def test_each_rule_refuses_in_order(name: str, what: str) -> None:
    """The danger: a bidi override that shows exe.png as png.exe, or a name that smuggles in a
    folder. The control character is named before the /, since it's checked first."""
    code, said, _ = refused(name)
    assert (code, said) == ("files.bad-name", what)


def test_each_refusal_gives_its_fix() -> None:
    assert refused("a\u202eb")[2] == "remove it and send the file again."
    assert refused("a/b")[2] == "send the file's name without folders."
    assert refused("")[2] == "give the file a name, such as notes.txt, and send the file again."
    assert refused("x" * 17, 16)[2] == ("shorten it to 16 characters or fewer, or raise "
                                        "files.name_max_chars.")  # fmt: skip


@pytest.mark.parametrize(
    ("name", "kept"),
    [
        ("Cafe\u0301.txt", "Café.txt"),  # NFC: one é, one code point.
        ("  bug report.png  ", "bug report.png"),  # Trimmed; the inner space stays.
        ("what? why: notes.txt", "what? why: notes.txt"),  # Never a path, so : and ? are fine.
        ("スクリーンショット 2026-12-14.png", "スクリーンショット 2026-12-14.png"),
        ("x" * 120, "x" * 120),
        (" " + "x" * 120 + " ", "x" * 120),  # Trimmed before it's counted.
    ],
)
def test_names_kept_as_people_wrote_them(name: str, kept: str) -> None:
    """The danger: a fine name refused, or one changed beyond NFC and trimming."""
    assert clean_file_name(name, 120) == kept


@pytest.mark.parametrize(
    ("name", "format_name"),
    [("shot.png", "PNG"), ("SHOT.PNG", "PNG"), ("a.jpg", "JPEG"), ("a.JPEG", "JPEG"),
     ("a.gif", "GIF"), ("a.Gif", "GIF"), ("a.webp", "WebP"), ("spec.PDF", "PDF")],
)  # fmt: skip
def test_a_name_that_says_its_format_in_any_case(name: str, format_name: str) -> None:
    check_name(name, FORMATS[format_name])


@pytest.mark.parametrize(
    ("name", "format_name", "what", "fix"),
    [
        ("report.png", "PDF", "report.png holds a PDF.",
         "rename it report.pdf, or upload the PNG you meant."),
        ("spec.pdf", "PNG", "spec.pdf holds a PNG.",
         "rename it spec.png, or upload the PDF you meant."),
        ("a.JPG", "GIF", "a.JPG holds a GIF.", "rename it a.gif, or upload the JPEG you meant."),
        ("notes.txt", "WebP", "notes.txt holds a WebP, but its name doesn't end in .webp.",
         "rename it notes.webp."),
        ("photo", "JPEG", "photo holds a JPEG, but its name doesn't end in .jpg.",
         "rename it photo.jpg."),
    ],
)  # fmt: skip
def test_a_name_that_says_another_format_is_refused(
    name: str, format_name: str, what: str, fix: str
) -> None:
    """The danger: a name that says one format and holds another, to trick someone into opening
    the wrong thing."""
    with pytest.raises(FileRefused) as caught:
        check_name(name, FORMATS[format_name])
    assert (caught.value.code, caught.value.what, caught.value.fix) == (
        "files.name-mismatch",
        what,
        fix,
    )


@pytest.mark.parametrize("name", ["notes.md", "trace.log", "x.png", "Makefile", ".bashrc", "a.b.c"])
def test_text_may_have_any_ending_or_none(name: str) -> None:
    check_name(name, TEXT)
