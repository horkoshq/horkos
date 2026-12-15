"""The files section: the largest file Horkos keeps, which kinds of file it keeps, the longest
file name, what one room may hold, and how file ids are shown.

Every field has a default, so the section is optional. horkos.files reads it. The rule across
sections, that files.id_prefix is neither rooms.id_prefix nor messages.id_prefix, is in
HorkosConfig's validator (horkos.config.root). Horkos tells a
file's format from its bytes, never from its name: PNG, JPEG, GIF and WebP are image, PDF is pdf,
and UTF-8 text is text. Everything else is refused, HTML and SVG included, unless it's plain
UTF-8 text, which is kept as text/plain: Horkos never stores anything a browser would run.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, Strict, model_validator
from pydantic_core import PydanticCustomError

from horkos.config.base import ConfigModel

FileKind = Literal["image", "pdf", "text"]
PREFIX_SHAPE = re.compile(r"[A-Z][A-Z0-9]{0,5}")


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


def _check_prefix(value: str) -> str:
    if PREFIX_SHAPE.fullmatch(value) is None:
        raise PydanticCustomError(
            "file_prefix",
            "{value} isn't a file id prefix. Use 1 to 6 capital letters or digits, starting with "
            "a letter, such as F or FILE.",
            {"value": value},
        )
    return value


FilePrefix = Annotated[
    str,
    AfterValidator(_check_prefix),
    Field(
        json_schema_extra={
            "pattern": f"^{PREFIX_SHAPE.pattern}$",
            "patternErrorMessage": "1 to 6 capital letters or digits, starting with a letter, "
            "such as F or FILE.",
        }
    ),
]
MaxBytes = Annotated[int, Strict(), Field(ge=1024, le=1_073_741_824)]
NameChars = Annotated[int, Strict(), Field(ge=16, le=255)]
QuotaBytes = Annotated[int, Strict(), Field(ge=1_048_576, le=1_099_511_627_776)]


class FilesSection(ConfigModel):
    """The files people attach: how large one may be, which kinds are kept, how long a name may
    be, what one room may hold, and how their ids are shown. Each file is kept once, named by the
    SHA-256 of its bytes, in the state folder."""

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

    room_quota_bytes: QuotaBytes = Field(default=1_073_741_824, examples=[1_073_741_824])
    """What one room may hold, in bytes, from 1048576 (1 MiB) to 1099511627776 (1 TiB): 1073741824
    is 1 GiB. Each distinct file counts once, so the same file uploaded twice costs nothing more.
    At least max_bytes, or no file of the largest size could ever fit. Lowering it never removes a
    file: a room over its new quota takes no new file until it's back under."""

    id_prefix: FilePrefix = Field(default="F", examples=["F", "FILE"])
    """The letters before the number in every file id: F shows F-1042. 1 to 6 capital letters or
    digits, starting with a letter, and neither rooms.id_prefix nor messages.id_prefix, or F-3
    could name two things. It's display only: the number is the file's place in the ledger, so
    changing the prefix changes how every file is shown, old ones included."""

    @model_validator(mode="after")
    def _quota_holds_a_file(self) -> Self:
        if self.room_quota_bytes < self.max_bytes:
            raise PydanticCustomError(
                "files_quota_below_file",
                "room_quota_bytes is {quota}, below max_bytes, {largest}, so a file of the largest "
                "size could never fit in a room. Make room_quota_bytes at least max_bytes, or "
                "lower max_bytes.",
                {
                    "quota": self.room_quota_bytes,
                    "largest": self.max_bytes,
                    "key_path": "files.room_quota_bytes",
                },
            )
        return self
