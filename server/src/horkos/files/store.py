"""FileStore: the files folder of one state folder, where each file is kept once by its SHA-256.

    store = FileStore.open(state_folder, config.files)  # clears incoming/, checks long paths
    with store.upload("bug report.png") as upload:      # the name, checked now
        for chunk in chunks:
            upload.write(chunk)                          # hashed, counted and sniffed
        stored = upload.finish()                         # format and name checked, then kept

Opening clears incoming/: anything there is an upload that never finished, since a store is
opened only by the process that holds the state folder's lock (the server), so no upload can be
in progress then. It also checks the longest paths it can make, sha256/xx/<64 digits> and
incoming/<12 digits>.part, against Windows' limit (horkos.state.paths), and refuses to open with
the fix, so the problem shows at start rather than on the first upload.

A hash from outside becomes a path only once it's 64 lowercase hex digits: anything else, such as
../x, raises ValueError before a path is made. Each upload's own name is secrets.token_hex(6), 12
random hex digits: a name of our own, not tempfile's, so its shape is known for the long-path
check and it's made, like every file here, by horkos.durable's new_private: O_EXCL, 0600, and a
link refused on Windows. Source, checked 14 Dec 2026:
https://docs.python.org/3.12/library/secrets.html#secrets.token_hex.
"""

import hashlib
import re
import secrets
from io import BufferedReader
from pathlib import Path

from horkos.config import FilesSection
from horkos.durable import new_private, private_folder, remove, remove_tree, sync_folder
from horkos.files.errors import FileRefused
from horkos.files.names import clean_file_name
from horkos.files.upload import Upload, refused
from horkos.logs import event
from horkos.state.paths import FILE_LIMIT, FOLDER_LIMIT, path_too_long

FOLDER, STORED, INCOMING = "files", "sha256", "incoming"
HASH = re.compile(r"[0-9a-f]{64}")
PART = ".part"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


class FileStore:
    """The files folder: files/sha256/<first 2 digits>/<SHA-256> for each file kept, and
    files/incoming/<random>.part for each upload being written. Every folder is owner-only (0700)
    and every file owner-only (0600)."""

    def __init__(self, folder: Path, settings: FilesSection) -> None:
        """Use FileStore.open, which makes the folders and clears incoming/."""
        self.folder, self.settings = folder, settings
        self.stored, self.incoming = folder / STORED, folder / INCOMING

    @classmethod
    def open(cls, state_folder: Path, settings: FilesSection) -> "FileStore":
        """The store in `state_folder`, made if it's missing, with incoming/ cleared. Raises
        PathTooLong, with its fix, when Windows' limit would be passed while long paths are off."""
        folder = state_folder / FOLDER
        longest = ((folder / STORED / "ff", FOLDER_LIMIT), (folder / STORED / "ff" / ("f" * 64),
                   FILE_LIMIT), (folder / INCOMING / f"{'f' * 12}{PART}", FILE_LIMIT))  # fmt: skip
        if (problem := path_too_long(longest)) is not None:
            raise problem
        store = cls(folder, settings)
        private_folder(store.stored)
        leftovers = list(private_folder(store.incoming).iterdir())
        for each in leftovers:
            if each.is_dir() and not each.is_symlink():
                remove_tree(each)
            else:
                remove(each)
        if leftovers:
            event("files.incoming_cleared", f"Cleared {_plural(len(leftovers), 'upload')} that "
                  "never finished.", count=len(leftovers))  # fmt: skip
        return store

    def upload(self, name: str) -> Upload:
        """A new upload of a file called `name`, to use in a with-block. The name is checked
        first (horkos.files.names), so a bad name is refused before any byte is read."""
        try:
            name = clean_file_name(name, self.settings.name_max_chars)
        except FileRefused as error:
            refused(error, 0)
            raise
        part = self.incoming / f"{secrets.token_hex(6)}{PART}"
        return Upload(part, new_private(part), self.path_of, name, self.settings)

    def path_of(self, sha256: str) -> Path:
        """Where the file `sha256` is kept, or ValueError when it isn't 64 lowercase hex digits:
        a hash from outside never becomes any other path."""
        if HASH.fullmatch(sha256) is None:
            raise ValueError("A stored file is named by its SHA-256: 64 lowercase hex digits.")
        return self.stored / sha256[:2] / sha256

    def open_file(self, sha256: str) -> BufferedReader:
        """The stored file `sha256`, open to read in binary. FileNotFoundError when it's missing."""
        return self.path_of(sha256).open("rb")

    def has(self, sha256: str) -> bool:
        return self.path_of(sha256).is_file()

    def verify(self, sha256: str) -> bool:
        """Whether the stored file `sha256` still holds the bytes it's named by, read in chunks
        (hashlib.file_digest). FileNotFoundError when it's missing."""
        with self.open_file(sha256) as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == sha256

    def remove(self, sha256: str) -> int:
        """Remove the stored file `sha256` and sync its folder; the bytes it held, 0 when it was
        gone already. Only start_files calls it, for content no record names (horkos.files.start).
        The two-digit folder stays, since another upload may be writing into it."""
        path = self.path_of(sha256)
        try:
            size = path.stat().st_size
            path.unlink()
        except FileNotFoundError:
            return 0
        sync_folder(path.parent)
        return size

    def hashes(self) -> list[str]:
        """Every stored hash, sorted. Only a well-formed hash in the folder of its first two
        digits counts: anything else in sha256/ is ignored, and logged once as files.stray."""
        found: list[str] = []
        strays = 0
        for folder in sorted(self.stored.iterdir()):
            if not folder.is_dir():
                strays += 1
                continue
            inside = list(folder.iterdir())
            good = sorted(each.name for each in inside if HASH.fullmatch(each.name)
                          and each.name[:2] == folder.name and each.is_file())  # fmt: skip
            found += good
            strays += len(inside) - len(good)
        if strays:
            event("files.stray", f"Ignored {_plural(strays, 'thing')} in files/sha256/ that "
                  "isn't a stored file.", count=strays)  # fmt: skip
        return found
