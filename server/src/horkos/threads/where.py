"""Which room and thread a command names, and the books the read commands rebuild.

A thread is named R-2/checkout-api alone, or checkout-api with --room R-2, in any case. --room
defaults to the only active room when exactly one is active; otherwise the command refuses,
naming the active rooms, exit 2. The reads rebuild the rooms, threads and files from the ledger
read-only, with the loaders the server uses, so they work with or without the server; the
changes ask the server which rooms are active. The file book is load_files alone: a read never
opens the file store and never sweeps it. Its prefix is files.id_prefix, or its default when only
--ledger is given, as the messages' prefix is.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from horkos.config import FilesSection, LoadedConfig, MessagesSection, ThreadsSection
from horkos.files.model import FileBook
from horkos.files.start import load_files
from horkos.ledger.commands.location import ConfigOption, LedgerOption, ledger_path, open_ledger
from horkos.output import Console, ExitCode
from horkos.rooms import EMPTY as NO_ROOMS
from horkos.rooms import ReplayError as RoomReplayError
from horkos.rooms import Room, RoomBook, Status, load_book
from horkos.state.locate import fail, load
from horkos.threads.actions import Settings
from horkos.threads.decision import main_title
from horkos.threads.events import ReplayError
from horkos.threads.model import EMPTY, Thread, ThreadBook
from horkos.threads.replay import load_threads

RoomOption = Annotated[str | None, typer.Option("--room", help="The room: its id or number. "
                       "Without it, the only active room.", show_default=False)]  # fmt: skip


@dataclass(frozen=True, slots=True)
class Books:
    """The rooms, threads and files of the project's ledger, and the settings they're shown
    with."""

    rooms: RoomBook
    threads: ThreadBook
    files: FileBook
    settings: Settings
    ledger: Path
    files_section: FilesSection
    """The files section, for its quota; its defaults when no config was read."""


def settings_of(loaded: LoadedConfig | None) -> Settings:
    """The threads and messages sections; their defaults when no config was read."""
    if loaded is None:
        return Settings(ThreadsSection(), MessagesSection())
    return Settings.of(loaded.config)


def read_books(out: Console, ledger: LedgerOption, config: ConfigOption) -> Books:
    """The books, rebuilt from the ledger read-only; empty ones when there's no ledger yet."""
    loaded = load(out, config) if ledger is None else None
    settings = settings_of(loaded)
    section = loaded.config.files if loaded else FilesSection()
    prefix = section.id_prefix
    path = ledger_path(out, ledger, config)
    if not path.is_file():
        return Books(NO_ROOMS, EMPTY, FileBook(prefix), settings, path, section)
    with open_ledger(out, ledger, config) as reader:
        try:
            rooms = load_book(reader)
            threads = load_threads(reader, rooms)
            files = load_files(reader, rooms, prefix)
            return Books(rooms, threads, files, settings, path, section)
        except (RoomReplayError, ReplayError) as error:
            out.fail(error.what, error.fix, error_code=error.code)


def split(reference: str) -> tuple[str | None, str]:
    """R-2/checkout-api as (R-2, checkout-api); checkout-api as (None, checkout-api)."""
    room, slash, thread = reference.partition("/")
    return (room, thread) if slash else (None, reference)


def which_room(out: Console, given: str | None, named: str | None, active: list[str]) -> str:
    """The room a command is for: the one its thread names, --room, or the only active room."""
    if given is not None and named is not None and given.lower() != named.lower():
        _refuse(out, f"The thread names the room {named}, and --room names {given}.",
                f"give the room once: {named}/<thread>, or --room {given}.")  # fmt: skip
    if (chosen := named or given) is not None:
        return chosen
    if len(active) == 1:
        return active[0]
    rooms = (
        f"{len(active)} rooms are active ({', '.join(active)})" if active else "no room is active"
    )
    example = active[0] if active else "R-1"
    _refuse(out, f"Which room? --room defaults to the only active room, and {rooms}.",
            f"give one with --room, such as --room {example}.")  # fmt: skip


def _refuse(out: Console, what: str, fix: str) -> NoReturn:
    fail(out, what, fix, ExitCode.USAGE, error_code="threads.which-room")


def active_ids(rooms: RoomBook) -> list[str]:
    return [room.id for room in sorted(rooms.with_status(Status.ACTIVE), key=lambda r: r.number)]


def read_room(out: Console, books: Books, given: str | None, named: str | None = None) -> Room:
    """The room a read command is for, from the ledger's book, or the command ends, exit 1."""
    reference = which_room(out, given, named, active_ids(books.rooms))
    if (room := books.rooms.find(reference)) is None:
        fail(out, f"There's no room {reference}.", "run horkos rooms --all to list every room.",
             error_code="rooms.not-found")  # fmt: skip
    return room


def read_thread(out: Console, books: Books, room: Room, thread: str) -> Thread:
    """The thread `thread` of `room`, main included, or the command ends, exit 1."""
    found = books.threads.thread(books.rooms, room.id, thread, main_title(books.settings))
    if found is None:
        fail(out, f"{room.id} has no thread {thread}.", f"run horkos threads --room {room.id} "
             "--all to list its threads.", error_code="threads.not-found")  # fmt: skip
    return found
