"""horkos.threads: threads and messages, and the one writer of their events.

A thread is a conversation inside one room. Every room has the thread main from the moment it's
opened; other threads are opened for one topic, completed when it's done, and reopened if it
comes back. A message is one post in one thread: text written by one person (or, from P1.4-2, one
agent), numbered by the ledger and never changed. Threads are a book; messages are a log: threads
follow ADR-0010 (a pure decide, a pure evolve, one service, rebuilt at start from thread.*
events), while messages are never held in memory or replayed, but read from the ledger a page at
a time, since deciding whether one may be posted needs only the room's status and the thread's,
and the room's file book for the files it attaches (horkos.threads.attachments).

Thread and room decisions share one lock, the room service's (ADR-0011), so an ended room or a
completed thread never takes a post, even under races.

The package, in the order a change flows through it:

    text.py       titles, reasons, ids made from titles, tags, and clean_message
    model.py      ThreadStatus, Thread and ThreadBook, with main as a rule
    actions.py    OpenThread, RenameThread, TagThread, Complete, Reopen and Post, and Settings
    events.py     the thread.* and message.posted events, their streams, keys and ReplayError
    errors.py     ThreadError and each kind of refusal
    attachments.py  the files a post attaches: the list's checks, the records', and their refusals
    decide.py     decide(rooms, threads, action, settings, now, previous): both orders of checks
    decision.py   what decide returns, and the checks its orders share
    lifecycle.py  rename, tag, complete and reopen, by the order of checks on a thread
    evolve.py     evolve(book, event, rooms): the only code that turns thread events into threads
    service.py    ThreadService: the one writer, under rooms.serialized(), and its listeners
    replay.py     load_threads(reader, rooms): thread events only, upcast, evolved
    start.py      start_threads: the service as the server starts it
    messages.py   a thread's messages a page at a time, one message by id, the newest
    history.py    a thread's lifecycle history, a page at a time
    describe.py   a thread and a message as JSON, the list's order, and STATUS_TONES
    where.py      which room and thread a command names, and the --room default
    commands.py   horkos threads, which reads the ledger
    show.py       horkos threads show, which reads the ledger
    changes.py    horkos threads new, rename, tag, complete and reopen, through the server
    remote.py     the room a change is for, the API paths, and the result line
    talk.py       horkos post, through the server, and horkos read, from the ledger
    printing.py   message text printed in a terminal, every refused character shown as U+XXXX
    cli.py        register(), which adds them to the root app

Docs: docs/reference/threads.md, ADR-0010 for the pattern, and ADR-0011 for the lock.
"""

from horkos.threads.actions import (
    Complete,
    OpenThread,
    Post,
    RenameThread,
    Reopen,
    Settings,
    TagThread,
    ThreadAction,
)
from horkos.threads.decide import Decision, Refused, Unchanged, Write, decide
from horkos.threads.errors import ThreadError
from horkos.threads.events import ReplayError
from horkos.threads.evolve import evolve
from horkos.threads.model import EMPTY, Thread, ThreadBook, ThreadStatus
from horkos.threads.replay import load_threads
from horkos.threads.service import Outcome, ThreadChange, ThreadService
from horkos.threads.start import start_threads

__all__ = [
    "EMPTY",
    "Complete",
    "Decision",
    "OpenThread",
    "Outcome",
    "Post",
    "Refused",
    "RenameThread",
    "Reopen",
    "ReplayError",
    "Settings",
    "TagThread",
    "Thread",
    "ThreadAction",
    "ThreadBook",
    "ThreadChange",
    "ThreadError",
    "ThreadService",
    "ThreadStatus",
    "Unchanged",
    "Write",
    "decide",
    "evolve",
    "load_threads",
    "start_threads",
]
