"""The token file, `<state folder>/access-token`: the access token and a newline, nothing else.

The server writes it before it listens, so anything that finds the server through server.json can
read the token by then, and removes it when it stops, after its listeners close and before the
state lock is released. A crash leaves it behind, which is harmless: no server accepts it, and
the next start replaces it. It's never in a backup (horkos.backups.contents).

**Writing** is atomic, like server.json's: a temporary file made in the same folder with
os.open(O_CREAT | O_EXCL | O_WRONLY, 0o600), so it's born owner-only and can't be a file someone
planted, then flushed, synced and moved into place with os.replace(), which is atomic, "a POSIX
requirement". Then it's checked: on Linux and macOS the file must be a regular file of mode 0600
owned by this user. Windows has no such modes: there, the file inherits the state folder's
protection, which is your user profile's, so the folder must be inside your profile (where the
standard state folder is). A token in a folder others may read is refused: the server won't start.

**Reading**, for the CLI, refuses a link, a file of another user, or one others can read or
write, since someone else could have read the token or put their own there.
Sources, checked 13 Dec 2026: https://docs.python.org/3/library/os.html#os.open,
https://docs.python.org/3/library/os.html#os.replace and
https://learn.microsoft.com/en-us/windows/win32/secauthz/access-control-lists
"""

import contextlib
import errno
import os
import secrets
import stat
import sys
from pathlib import Path

from horkos.access.errors import (
    CantWriteToken,
    TokenMalformed,
    TokenMissing,
    TokenUnreadable,
    TokenUnsafe,
)
from horkos.access.formats import ACCESS_TOKEN, WHOLE_TOKEN
from horkos.state.holder import replace_atomically
from horkos.state.paths import state_path
from horkos.state.standard import standard_root

NO_FOLLOW = getattr(os, "O_NOFOLLOW", 0)
"""Opens fail on a link, where the system has the flag: Linux and macOS."""
BINARY = getattr(os, "O_BINARY", 0)
"""No newline translation on Windows."""


def token_path(folder: Path) -> Path:
    """Where the token file is in the state folder `folder`."""
    return state_path(folder, ACCESS_TOKEN)


def unsafe_mode(found: os.stat_result) -> str | None:
    """Why a token file with these stats isn't owner-only on Linux and macOS, or None."""
    if sys.platform == "win32":  # pragma: no cover - never called there: unsafe_folder is.
        return None
    if not stat.S_ISREG(found.st_mode):
        return "it isn't a regular file"
    if found.st_uid != os.geteuid():
        return "another user owns it"
    if found.st_mode & 0o077:
        return f"its mode is {stat.S_IMODE(found.st_mode):04o}, so other users can read it"
    return None


def unsafe_folder(folder: Path, home: Path | None = None) -> str | None:
    """Why `folder` doesn't protect a token on Windows, or None: inside your profile or the
    standard root, it inherits their protection; elsewhere, other users may read it."""
    where = folder.resolve()
    if any(where.is_relative_to(root.resolve()) for root in (home or Path.home(), standard_root())):
        return None
    return "its folder is outside your user profile, so other users may be able to read it"


def write_token(folder: Path, token: str, *, platform: str = sys.platform) -> Path:
    """Write `token` to the token file in `folder`, atomically and owner-only, and check it.
    Raises CantWriteToken with the path and the reason."""
    target = token_path(folder)
    temporary = folder / f".{ACCESS_TOKEN}.{secrets.token_hex(4)}.tmp"
    try:
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | BINARY | NO_FOLLOW, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(f"{token}\n".encode("ascii"))
            file.flush()
            os.fsync(file.fileno())
        replace_atomically(str(temporary), target)
        problem = unsafe_folder(folder) if platform == "win32" else unsafe_mode(target.lstat())
    except OSError as error:
        with contextlib.suppress(OSError):
            temporary.unlink()
        problem = error.strerror or str(error)
    if problem is not None:
        raise CantWriteToken(
            f"Can't write the access token to {target}: {problem}.",
            "check that the state folder is yours and that you can write to it, or set "
            "paths.state to a folder in your home folder.",
        )
    return target


def read_token(folder: Path, *, platform: str = sys.platform) -> str:
    """The access token in `folder`'s token file. Raises a TokenFileError that says what's wrong
    and the fix: missing, unreadable, unsafe or malformed."""
    path = token_path(folder)
    try:
        fd = os.open(path, os.O_RDONLY | BINARY | NO_FOLLOW)
    except FileNotFoundError:
        raise TokenMissing(path) from None
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise TokenUnsafe(path, "it's a link, which someone may have planted") from None
        raise TokenUnreadable(path, error.strerror or str(error)) from None
    try:
        problem = unsafe_folder(folder) if platform == "win32" else unsafe_mode(os.fstat(fd))
        if problem is not None:
            raise TokenUnsafe(path, problem)
        text = os.read(fd, 256).decode("ascii", "replace").removesuffix("\n")
    finally:
        os.close(fd)
    if WHOLE_TOKEN.fullmatch(text) is None:
        raise TokenMalformed(path)
    return text


def remove_token(folder: Path) -> None:
    """Remove the token file, if it's there. One that can't be removed is left: no server
    accepts it, and the next start replaces it."""
    with contextlib.suppress(OSError):
        token_path(folder).unlink()
