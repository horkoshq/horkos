"""The files section: the largest file Horkos keeps, which kinds of file it keeps, and the longest
file name.

Every field has a default, so the section is optional. horkos.files reads it. Horkos tells a
file's format from its bytes, never from its name: PNG, JPEG, GIF and WebP are image, PDF is pdf,
and UTF-8 text is text. Everything else is refused, HTML and SVG included, unless it's plain
UTF-8 text, which is kept as text/plain: Horkos never stores anything a browser would run.
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, Field, Strict
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel

FileKind = Literal["image", "pdf", "text"]


def _check_kinds(kinds: tuple[FileKind, ...]) -> tuple[FileKind, ...]:
    if not kinds:
        raise PydanticCustomError(
            "files_no_kind",
            "kinds is empty, so no file could be kept. List at least one of image, pdf and text.",
        )
    for kind in kinds:
        if kinds.count(kind) > 1:
            raise PydanticCustomError(
                "files_kind_twice",
                "kinds lists {kind} {count} times. List each kind once.",
                {"kind": kind, "count": kinds.count(kind)},
            )
    return kinds


Kinds = Annotated[
    tuple[FileKind, ...],
    AfterValidator(_check_kinds),
    Field(json_schema_extra={"uniqueItems": True, "minItems": 1}),
]
MaxBytes = Annotated[int, Strict(), Field(ge=1024, le=1_073_741_824)]
NameChars = Annotated[int, Strict(), Field(ge=16, le=255)]


class FilesSection(ConfigModel):
    """The files people attach: how large one may be, which kinds are kept, and how long a name
    may be. Each file is kept once, named by the SHA-256 of its bytes, in the state folder."""

    max_bytes: MaxBytes = Field(default=26_214_400, examples=[26_214_400])
    """The largest file kept, in bytes, from 1024 (1 KiB) to 1073741824 (1 GiB): 26214400 is
    25 MiB. An upload stops at the first byte past it, so a file too large costs neither disk nor
    time. Raising it lets bigger files in; from P1.3-6b each room's quota still caps the total."""

    kinds: Kinds = Field(default=("image", "pdf", "text"), examples=[["image", "text"]])
    """Which kinds of file are kept: any of image (PNG, JPEG, GIF and WebP), pdf and text (UTF-8),
    each listed once, at least one. A kind left out is refused, with a fix that names this key.
    Turning a kind off later never removes a file already kept. HTML and SVG are kept only as
    text, shown as plain text and never run."""

    name_max_chars: NameChars = Field(default=120, examples=[120])
    """The longest file name, in characters (code points), from 16 to 255. The name is shown and
    used when the file is downloaded; it never names a file on disk."""
