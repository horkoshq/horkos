"""horkos.files: every file kept for a room is recorded in the ledger with who uploaded it, when
and under what name, so a file's id always means the same bytes, and each room's quota counts each
distinct file once.

Horkos keeps each file you attach once, named by the SHA-256 of its bytes, in your state folder:
it checks the size, the format and the name as the bytes arrive, and either keeps the whole file
or keeps nothing. A file belongs to a room only once its file.uploaded event is written: the
bytes alone belong to no one. Records follow ADR-0010 (a pure decide, a pure evolve, one service,
rebuilt at start from file.* events) and decide under the rooms' lock (ADR-0011), so an ended
room takes no file and no room passes files.room_quota_bytes, even when uploads race.

The layout, in the state folder:

    files/
      sha256/
        9f/
          9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08
      incoming/
        7c1e0b9a4f2d.part     an upload being written; never a stored file

A stored file's name is its SHA-256 as 64 lowercase hex digits, in a folder named by its first
two, so no folder holds more than 256 folders, and every name is one any system can hold: no name
a person typed ever touches the disk. incoming/ is in the same files/ folder, so the move into
sha256/ is os.replace on one file system, which is atomic. A backup holds each file its ledger
records (horkos.backups.file_reader).

The package, in the order an upload flows through it, then what checks and shows the files:

    store.py    FileStore: open, upload, path_of, open_file, has, verify, hashes and remove
    upload.py   Upload, written chunk by chunk, then finished or left, and Stored, what it kept
    formats.py  the signature table, telling the format, and the UTF-8 text check
    names.py    clean_file_name, and the rule that an image's or a PDF's name says its format
    errors.py   FileRefused, with what happened, the fix, its code and its HTTP status
    model.py    FileRecord and FileBook, and why records are held in memory
    events.py   file.uploaded, its stream, payload and key, and ReplayError
    decide.py   Record, Settings, decide with its order of checks, and check_fits
    evolve.py   evolve: the only code that turns file events into records
    service.py  FileService: the one writer, under rooms.serialized(), and its listeners
    start.py    start_files: open the store, rebuild the book, sweep, check, log
    describe.py a file as JSON, its size in words, the record a file reference names, and the
                download's headers
    check.py    the store checked against the ledger, read-only: one copy, backups' too
    commands.py horkos files: a room's files and its usage, from the ledger
    check_command.py  horkos files check: missing, damaged and unrecorded files
    cli.py      registers both commands

The routes are horkos.server.file_upload and horkos.server.file_routes; attachments on messages
are horkos.threads.attachments, posted with files by horkos post --file
(horkos.threads.attach); and backups hold each file their ledger records
(horkos.backups.file_reader).
"""

from horkos.files.decide import Record, Settings, check_fits, decide
from horkos.files.errors import FileRefused
from horkos.files.events import ReplayError, upload_key
from horkos.files.evolve import evolve
from horkos.files.formats import Format, tell
from horkos.files.model import FileBook, FileRecord
from horkos.files.names import check_name, clean_file_name
from horkos.files.service import FileChange, FileService, Outcome
from horkos.files.start import load_files, start_files
from horkos.files.store import FileStore
from horkos.files.upload import Stored, Upload

__all__ = [
    "FileBook",
    "FileChange",
    "FileRecord",
    "FileRefused",
    "FileService",
    "FileStore",
    "Format",
    "Outcome",
    "Record",
    "ReplayError",
    "Settings",
    "Stored",
    "Upload",
    "check_fits",
    "check_name",
    "clean_file_name",
    "decide",
    "evolve",
    "load_files",
    "start_files",
    "tell",
    "upload_key",
]
