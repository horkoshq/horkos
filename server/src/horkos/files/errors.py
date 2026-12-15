"""FileRefused: why a file wasn't kept, as what happened and the fix, with its code in the error
catalogue (horkos.errors.file_codes) and the HTTP status the upload route answers with (P1.3-6c).

Each function below makes one refusal, so every message is written once. None holds a file's
bytes, and none is ever logged: a message can hold the file's name, which is what a person typed.
"""

from collections.abc import Iterable

MIB = 1024 * 1024
FORMATS = {"image": "PNG, JPEG, GIF or WebP images", "pdf": "PDFs", "text": "UTF-8 text"}
"""How each kind in files.kinds is named in a fix."""


class FileRefused(Exception):  # noqa: N818 (named for what happened)
    """A file wasn't kept: `what` happened and the `fix`, its catalogue `code`, and the HTTP
    `status` P1.3-6c answers with. Nothing of the file is left behind when it's raised."""

    def __init__(self, what: str, fix: str, code: str, status: int) -> None:
        super().__init__(what)
        self.what, self.fix, self.code, self.status = what, fix, code, status


def kept(kinds: Iterable[str]) -> str:
    """The formats `kinds` keeps, in words: "PNG, JPEG, GIF or WebP images, PDFs and UTF-8 text"."""
    words = [FORMATS[kind] for kind in kinds]
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def too_large(limit: int) -> FileRefused:
    mib = f"{limit / MIB:.{2 if limit >= MIB else 4}f}".rstrip("0").rstrip(".")
    return FileRefused(
        f"The file is larger than files.max_bytes, {mib} MiB ({limit} bytes).",
        "send a smaller file, or raise files.max_bytes in horkos.yaml, then restart the server.",
        "files.too-large", 413,
    )  # fmt: skip


def empty() -> FileRefused:
    return FileRefused("The file is empty: it has no bytes.",
                       "send the file again, and check that it holds something.",
                       "files.empty", 422)  # fmt: skip


def format_refused(seen: str, kinds: Iterable[str], first: str = "") -> FileRefused:
    """`seen` says what the file looks like; `first` is a fix that comes before the usual one."""
    return FileRefused(f"The file {seen}.", f"{first}send {kept(kinds)}, the formats files.kinds "
                       "keeps.", "files.format-refused", 415)  # fmt: skip


def kind_left_out(shown: str, kind: str, kinds: Iterable[str]) -> FileRefused:
    return FileRefused(
        f"The file is {shown}, and files.kinds leaves {kind} out.",
        f"send {kept(kinds)}, or add {kind} to files.kinds in horkos.yaml, then restart the "
        "server.",
        "files.format-refused", 415,
    )  # fmt: skip


def name_mismatch(what: str, fix: str) -> FileRefused:
    return FileRefused(what, fix, "files.name-mismatch", 422)


def bad_name(what: str, fix: str) -> FileRefused:
    return FileRefused(what, fix, "files.bad-name", 422)


def disk_full() -> FileRefused:
    return FileRefused("The disk holding the state folder is full, so the file wasn't kept.",
                       "free some space on that disk, then send the file again.",
                       "files.disk-full", 507)  # fmt: skip
