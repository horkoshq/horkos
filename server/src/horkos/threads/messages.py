"""Messages, read from the ledger: a thread's page, one message by id, and a thread's newest.

Messages are a log, not a book: never held in memory and never replayed at start. Deciding
whether a message may be posted needs only the room's status and the thread's, so each read goes
to the ledger. A thread's messages are its own stream, messages:R-2/checkout-api, read through
the stream index alone, newest first. A message's id is the prefix, a hyphen, and the seq of its
event: the ledger gives every event a number that only goes up and is never reused, so reading
one by id is the ledger's primary-key lookup and a check that the event is a message.posted.
Ids aren't consecutive, since other events take numbers in between: they're names, not counts.

These read the disk, so routes run them in a worker thread (asyncio.to_thread).
"""

import re
from dataclasses import dataclass

from horkos.ledger import MAX_PAGE, EventFilter, LedgerReader, StoredEvent, upcast
from horkos.threads.events import POSTED, messages_stream
from horkos.threads.model import Thread

MAX_LIMIT = 200
"""The most messages one page holds."""
NUMBER = re.compile(r"[1-9][0-9]{0,18}")


@dataclass(frozen=True, slots=True)
class MessagePage:
    """Up to a page of a thread's messages, newest first, and the seq to pass as `before` for the
    page before them, or None at the thread's first message."""

    messages: tuple[StoredEvent, ...]
    cursor: int | None


def message_page(reader: LedgerReader, thread: Thread, limit: int = 50,
                 before: int | None = None) -> MessagePage:  # fmt: skip
    """Up to `limit` of `thread`'s messages, newest first, before seq `before` when given. Only
    message.posted events are messages: anything else in the stream is skipped."""
    where = EventFilter(stream=messages_stream(thread.room, thread.id), before_seq=before)
    page = reader.page(where, min(limit, MAX_PAGE), newest_first=True)
    found = tuple(upcast(each) for each in page.events if each.type == POSTED)
    return MessagePage(found, page.cursor)


def newest_message(reader: LedgerReader, thread: Thread) -> StoredEvent | None:
    """`thread`'s newest message, or None: its last_message, read when asked, never stored."""
    found = message_page(reader, thread, 1).messages
    return found[0] if found else None


def message_seq(reference: str, prefix: str) -> int | None:
    """The seq a message reference names: the id with the current prefix in any case (M-1042,
    m-1042), or the number alone (1042). None for anything else."""
    head, dash, number = reference.rpartition("-")
    if dash and head.upper() != prefix:
        return None
    return int(number) if number.isascii() and NUMBER.fullmatch(number) else None


def one_message(reader: LedgerReader, seq: int) -> StoredEvent | None:
    """The message with seq `seq`, upcast, or None when that event isn't a message.posted."""
    found = reader.get(seq)
    return upcast(found) if found is not None and found.type == POSTED else None
