"""The actions on threads and messages, each a frozen request, and the settings decide reads.

An action holds what was asked, as it was asked: decide cleans its text and refuses text that
breaks a rule. Every one says who asks (`by`) and how they signed in (`via`).

- `room` is a room reference as a person typed it: R-2, r-2 or 2.
- `thread` is a thread id in any case: checkout-api, or main.
- `if_match` is None when no If-Match was sent, else the revisions the request accepts.
- `key` is the ledger key that makes a retry safe: threads.open:<Idempotency-Key> on OpenThread,
  messages.post:<Idempotency-Key> on Post.
- `files` on Post are file references as a person typed them, in the order sent: F-1042, f-1042
  or 1042 (horkos.threads.attachments).
"""

from dataclasses import dataclass
from typing import ClassVar

from horkos.config import HorkosConfig, MessagesSection, ThreadsSection
from horkos.threads.model import ThreadStatus


@dataclass(frozen=True, slots=True)
class Settings:
    """The two config sections threads and messages are decided by."""

    threads: ThreadsSection
    messages: MessagesSection

    @classmethod
    def of(cls, config: HorkosConfig) -> "Settings":
        """The two sections of a loaded config."""
        return cls(config.threads, config.messages)


@dataclass(frozen=True, slots=True, kw_only=True)
class Action:
    by: str
    via: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenThread(Action):
    """Open a thread for one topic. With no `id`, one is made from the title."""

    room: str
    title: str
    id: str | None = None
    tags: tuple[str, ...] = ()
    key: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class OnThread(Action):
    """An action on one thread."""

    room: str
    thread: str
    if_match: tuple[int, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RenameThread(OnThread):
    """Give a thread a new title, open or completed."""

    title: str


@dataclass(frozen=True, slots=True, kw_only=True)
class TagThread(OnThread):
    """Add tags to a thread and take tags off it, in one change."""

    add: tuple[str, ...] = ()
    remove: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Change(OnThread):
    """A change of status, with an optional reason. `name` is how threads.reason_required lists
    it; `verb` names its event, thread.completed; `gerund` is for messages."""

    reason: str | None = None
    name: ClassVar[str]
    verb: ClassVar[str]
    gerund: ClassVar[str]
    after: ClassVar[ThreadStatus]


@dataclass(frozen=True, slots=True, kw_only=True)
class Complete(Change):
    name, verb, gerund, after = "complete", "completed", "Completing", ThreadStatus.COMPLETED


@dataclass(frozen=True, slots=True, kw_only=True)
class Reopen(Change):
    name, verb, gerund, after = "reopen", "reopened", "Reopening", ThreadStatus.OPEN


@dataclass(frozen=True, slots=True, kw_only=True)
class Post(Action):
    """Post a message to a thread: permanent, never edited or deleted."""

    room: str
    thread: str
    text: str
    files: tuple[str, ...] = ()
    key: str | None = None


CHANGES: dict[str, type[Change]] = {kind.name: kind for kind in (Complete, Reopen)}
"""Each change of status by its name: complete and reopen."""

type ThreadAction = OpenThread | RenameThread | TagThread | Change | Post
