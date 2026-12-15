"""The thread and message events in the ledger, their streams, payloads and keys, and ReplayError.

Two streams per thread, so each is read through the stream index alone:

    thread:R-2/checkout-api     its lifecycle: opened, renamed, tagged, completed, reopened
    messages:R-2/checkout-api   its messages, every one a message.posted

main has only a messages stream: it has no lifecycle. Every payload names its `room` and
`thread`, so a reader of the whole ledger, such as the live view (P1.3-3), needs no stream
parsing. Every thread type is at version 1 (VERSION), and message.posted at version 2
(POSTED_VERSION), with `by` as the actor. The payloads, as recorded:

    thread.opened     {"room": "R-2", "thread": "checkout-api", "title": "Checkout API",
                       "tags": ["backend"], "via": "token"}
    thread.renamed    {"room": "R-2", "thread": "checkout-api", "title": "Checkout API v2",
                       "previous": "Checkout API", "via": "token"}
    thread.tagged     {"room": "R-2", "thread": "checkout-api", "tags": ["release"],
                       "added": ["release"], "removed": ["backend"], "via": "token"}
    thread.completed  {"room": "R-2", "thread": "checkout-api", "reason": null, "via": "token"}
    thread.reopened   {"room": "R-2", "thread": "checkout-api", "reason": "Found a bug",
                       "via": "session:3fa2b1c9"}
    message.posted    {"room": "R-2", "thread": "checkout-api",
                       "text": "The retry path fails here.", "files": [1042, 1043],
                       "via": "token"}

thread.opened carries threads.open:<Idempotency-Key> and message.posted carries
messages.post:<Idempotency-Key> when the request sent one; no other type carries a key.

message.posted's `files` are the seqs of the file records it attaches, in the order sent, all
of its own room (horkos.threads.attachments). Seqs, not ids: an id is files.id_prefix, a hyphen
and the seq, and the prefix is display only, so storing F-1042 would freeze today's prefix into
the ledger. Seqs, not a copy of each record: a record is permanent and never edited, so its seq
always names the same bytes, name, size and uploader, and a copy could one day disagree. Every
post is written at version 2, `"files": []` when it attaches none, so a reader sees one shape.
Version 1, written before P1.3-6, had no `files`; the upcaster in horkos.ledger.upcasters reads
it with `files: []`, and the stored event never changes.

P1.3-4 (redaction) will redact text, titles and reasons before they're appended.
"""

from horkos.json_data import JsonData
from horkos.rooms import ReplayError as RoomReplayError

OPENED, RENAMED, TAGGED = "thread.opened", "thread.renamed", "thread.tagged"
COMPLETED, REOPENED = "thread.completed", "thread.reopened"
POSTED = "message.posted"
PREFIX = "thread."
"""The prefix of every thread lifecycle event's type, for EventFilter. message.posted isn't one."""
TYPES = frozenset({OPENED, RENAMED, TAGGED, COMPLETED, REOPENED})
THREAD_STREAM, MESSAGES_STREAM = "thread:", "messages:"
OPEN_KEY, POST_KEY = "threads.open:", "messages.post:"
VERSION = 1
"""The version of every thread.* event."""
POSTED_VERSION = 2
"""message.posted's version: 2 since it holds `files`."""

type Payload = dict[str, JsonData]


def thread_stream(room: str, thread: str) -> str:
    """The stream of a thread's lifecycle: thread:R-2/checkout-api."""
    return f"{THREAD_STREAM}{room}/{thread}"


def messages_stream(room: str, thread: str) -> str:
    """The stream of a thread's messages: messages:R-2/checkout-api."""
    return f"{MESSAGES_STREAM}{room}/{thread}"


def open_key(idempotency_key: str) -> str:
    return OPEN_KEY + idempotency_key


def post_key(idempotency_key: str) -> str:
    return POST_KEY + idempotency_key


def opened(room: str, thread: str, title: str, tags: tuple[str, ...], via: str) -> Payload:
    return {"room": room, "thread": thread, "title": title, "tags": list(tags), "via": via}


def renamed(room: str, thread: str, title: str, previous: str, via: str) -> dict[str, JsonData]:
    return {"room": room, "thread": thread, "title": title, "previous": previous, "via": via}


def tagged(room: str, thread: str, tags: tuple[str, ...], added: tuple[str, ...],
           removed: tuple[str, ...], via: str) -> dict[str, JsonData]:  # fmt: skip
    return {"room": room, "thread": thread, "tags": list(tags), "added": list(added),
            "removed": list(removed), "via": via}  # fmt: skip


def changed(room: str, thread: str, reason: str | None, via: str) -> dict[str, JsonData]:
    """The payload of thread.completed and thread.reopened."""
    return {"room": room, "thread": thread, "reason": reason, "via": via}


def posted(room: str, thread: str, text: str, files: tuple[int, ...], via: str) -> Payload:
    """message.posted at POSTED_VERSION: `files` are file record seqs, in the order sent."""
    return {"room": room, "thread": thread, "text": text, "files": list(files), "via": via}


class ReplayError(RoomReplayError):
    """A thread history Horkos refuses to guess at: the event's `seq` and what was wrong with it.
    The server won't start on one (threads.bad-history). A kind of the rooms' ReplayError, since
    threads are a book of a room (ADR-0011), so whatever stops on one stops on both."""

    code = "threads.bad-history"

    def __init__(self, seq: int, problem: str) -> None:
        super().__init__(seq, problem)
        self.what = f"The ledger's thread history is impossible at event {seq}: {problem}."
        self.fix = (
            "run horkos ledger check, and report the event's seq with the bug report form: "
            "Horkos never guesses a thread's state."
        )
        self.args = (self.what,)
