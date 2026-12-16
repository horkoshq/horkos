"""horkos post --file: every file checked here first, then each uploaded, then one post.

A message never carries some of the files asked for, so the steps run in a fixed order:
1. Every path is checked locally, before any request: it exists, is a regular file (lstat, so a
   folder, a link or a device is refused) and opens for reading. Else exit 2, naming the path, and
   nothing is sent. Each file stays open until the command ends, so what's uploaded is the file
   that was checked.
2. When the command read horkos.yaml (Session.loaded), each file's size is checked against
   files.max_bytes and the count against messages.max_files, in the words the server would use,
   with its codes. Without the config, the server's own refusals stand.
3. The room is found, as horkos post finds it (horkos.threads.remote.room_for).
4. Each file is uploaded in the order given, POST /api/rooms/{room}/files?name=<its own name>,
   the body streamed from disk with its Content-Length (horkos.client.http), with a fresh
   Idempotency-Key, retried once after a lost connection as post is: the key makes the retry
   record the file once. The name sent is the path's last part as on disk; the server cleans
   and checks it.
5. talk.post_command posts once, with files set to the ids returned, in the same order.

A failure at step 4 ends the command with the server's words, fix and exit code, after the
failing file's name ("shot.png: ..."), and nothing is posted. Files uploaded before it stay as the
room's files: horkos files lists them, each counts once toward the quota, and they're harmless.
The fix says so. A name is printed only as horkos.threads.printing.shown makes it, and never
logged. Sources, checked 15 Dec 2026: https://docs.python.org/3.12/library/os.html#os.lstat,
https://docs.python.org/3.12/library/stat.html#stat.S_ISREG and
https://typer.tiangolo.com/tutorial/multiple-values/multiple-options/ (--file given again).
"""

import os
import secrets
import stat
import sys
from collections.abc import Generator, Sequence
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import quote

import typer

from horkos.files.errors import too_large
from horkos.output import ExitCode
from horkos.rooms.session import Session
from horkos.state.locate import fail
from horkos.threads.attachments import too_many_files
from horkos.threads.printing import shown

STAYED = "The files uploaded before it stay in the room's files; post again to attach them."


def _refuse(path: Path, why: str) -> typer.BadParameter:
    return typer.BadParameter(f"{shown(str(path))} {why}", param_hint="'--file'")


def _opened(path: Path, stack: ExitStack) -> BinaryIO:
    """`path` open to read, or a usage error naming it: step 1."""
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise _refuse(path, "isn't a regular file: give a file, not a folder, link or device.")
        return stack.enter_context(path.open("rb"))
    except FileNotFoundError:
        raise _refuse(path, "doesn't exist.") from None
    except OSError as error:
        raise _refuse(path, f"can't be read: {(error.strerror or str(error)).lower()}.") from None


@contextmanager
def checked(paths: Sequence[str]) -> Generator[list[tuple[str, BinaryIO]]]:
    """Each of `paths`, as typed, as its name and its open file, in order, closed when the block
    ends. Taken as text, not as Typer's Path, whose own readability check would speak first."""
    with ExitStack() as stack:
        yield [(Path(path).name, _opened(Path(path), stack)) for path in paths]


def within_limits(session: Session, files: list[tuple[str, BinaryIO]]) -> None:
    """Step 2: each file within files.max_bytes and the count within messages.max_files, when
    the command read horkos.yaml; with no config, no limit here, and the server's stand."""
    config = session.loaded.config if session.loaded is not None else None
    max_files = config.messages.max_files if config else len(files)
    max_bytes = config.files.max_bytes if config else sys.maxsize
    if len(files) > max_files:
        error = too_many_files(len(files), max_files)
        fail(session.out, error.what, error.fix, ExitCode.REFUSED, error_code=error.code)
    for name, file in files:
        if os.fstat(file.fileno()).st_size > max_bytes:
            refused = too_large(max_bytes)
            fail(session.out, f"{shown(name)}: {refused.what}", refused.fix,
                 error_code=refused.code)  # fmt: skip


def upload_all(session: Session, room: str, files: list[tuple[str, BinaryIO]]) -> list[Any]:
    """Step 4: each file uploaded to `room` in order; the file JSON the server returned for each."""
    uploaded: list[Any] = []
    for name, file in files:
        route = f"/api/rooms/{quote(room, safe='')}/files?name={quote(name, safe='')}"
        key = {"Idempotency-Key": secrets.token_urlsafe(32)}
        data = session.upload(route, file, key, retry=True, name=shown(name),
                              fix=STAYED if uploaded else "")  # fmt: skip
        uploaded.append(data["file"])
    return uploaded


def attached_words(files: list[Any]) -> str:
    """with 2 files: F-1042 shot.png, F-1043 trace.txt, for the result line; "" for none."""
    if not files:
        return ""
    listed = ", ".join(f"{each['id']} {shown(str(each['name']))}" for each in files)
    return f" with {len(files)} file{'' if len(files) == 1 else 's'}: {listed}"
