"""The threads' and messages' events (P1.3-2), registered by events.py in their areas: here so
the registry stays a module of its own size. Each row is the name, the level and the description,
as events.register takes them.

The ledger keeps the words; the log keeps the facts. Titles, reasons, tags and message text are
what people typed, so no record holds one: records name a room and a thread by id, a message by
its id, a reason only as has_reason, and a message's text only as its length. No record holds an
Idempotency-Key either. Thread ids are names people chose, like room ids, and are logged.
"""

from typing import Literal

type ThreadLevel = Literal["info", "error"]

CHANGE = ": the room and thread ids, by, via, and has_reason. Never its title, tags or reason."

# fmt: off
THREAD_EVENTS: tuple[tuple[str, ThreadLevel, str], ...] = (
    ("threads.loaded", "info", "The server read its threads from the ledger at start: how many "
     "are open and completed. Every room's main is a rule, so it isn't counted."),
    ("threads.opened", "info", "A thread was opened" + CHANGE),
    ("threads.renamed", "info", "A thread was renamed" + CHANGE),
    ("threads.tagged", "info", "A thread's tags were changed" + CHANGE),
    ("threads.completed", "info", "A thread was completed" + CHANGE),
    ("threads.reopened", "info", "A thread was reopened" + CHANGE),
    ("threads.listener_failed", "error", "Code told of a thread change or a post raised: the "
     "error, the room and the thread. The change stands, and the next listener is still told."),
)
MESSAGE_EVENTS: tuple[tuple[str, ThreadLevel, str], ...] = (
    ("messages.posted", "info", "A message was posted: the room and thread ids, the message's "
     "id, by, via, chars, its length, and files, how many it attaches. Never its text, and never "
     "a file's id or name."),
)
# fmt: on
