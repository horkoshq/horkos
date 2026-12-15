"""ThreadError: a refused thread action or post, with what happened, the fix, its code and status.

It has the shape of a room's refusal (horkos.rooms.RoomError), so the API and the CLI answer both
alike, and a room that isn't there is P1.3-1's own rooms.not-found. Each kind is made by one
function here, so its words are the same in the API, the CLI and the docs. No message holds a
title, a reason, a tag the operator typed, a message's text or an idempotency key: they name
rooms, threads and messages by id. The codes are in horkos.errors.thread_codes.
"""

from collections.abc import Sequence

from horkos.rooms import Room, RoomError
from horkos.threads.model import Thread

ENDED_FIX = "an ended room stays for the record: read it, or open a new room with horkos rooms new."
SHOWN_OPEN = 10
"""The most open threads a too-many-open refusal names."""


class ThreadError(RoomError):
    """A refusal by a thread or message rule. Equal when every fact is, as RoomError."""


def _shown(reference: str) -> str:
    return reference if len(reference) <= 64 and reference.isprintable() else "with that name"


def not_found(room: Room, reference: str) -> ThreadError:
    return ThreadError(f"{room.id} has no thread {_shown(reference)}.",
                       f"use a thread's id: horkos threads --room {room.id} --all lists them.",
                       "threads.not-found", 404, {"room": room.id})  # fmt: skip


def changed(thread: Thread) -> ThreadError:
    return ThreadError(f"{thread.ref} has changed since you read it: its revision is "
                       f"{thread.revision} now.", "reload the thread and decide again.",
                       "threads.changed", 412, {"revision": thread.revision})  # fmt: skip


def room_ended(room: Room) -> ThreadError:
    return ThreadError(f"{room.id} has ended, so its threads can't change.", ENDED_FIX,
                       "threads.room-ended", 409)  # fmt: skip


def main_fixed(thread: Thread, verb: str) -> ThreadError:
    return ThreadError(f"{thread.ref} is the room's main thread, so it can't be {verb}.",
                       "open a thread for one topic; main is the room's own conversation.",
                       "threads.main-fixed", 409)  # fmt: skip


def id_taken(room: Room, thread: str) -> ThreadError:
    return ThreadError(f"{room.id} has a thread {thread} already: ids are never reused, even "
                       "after a thread is completed.", "give another id, or leave id out to "
                       "have one made from the title.", "threads.id-taken", 409,
                       {"thread": f"{room.id}/{thread}"})  # fmt: skip


def key_reused(ref: str) -> ThreadError:
    return ThreadError(f"This Idempotency-Key opened {ref}, with a different room, title, id or "
                       "tags.", "send a new key for a new thread, and reuse a key only to retry "
                       "the same request.", "threads.key-reused", 409, {"thread": ref})  # fmt: skip


def too_many_open(room: Room, open_ids: Sequence[str], max_open: int, doing: str) -> ThreadError:
    shown = ", ".join(open_ids[:SHOWN_OPEN])
    more = len(open_ids) - SHOWN_OPEN
    shown += f" and {more} more" if more > 0 else ""
    return ThreadError(
        f"Can't {doing}: {room.id} has {len(open_ids)} open threads ({shown}), main included, "
        f"and threads.max_open allows {max_open}.",
        "complete an open thread first, or raise threads.max_open in horkos.yaml.",
        "threads.too-many-open", 409,
        {"open": list(open_ids[:SHOWN_OPEN]), "max_open": max_open},
    )  # fmt: skip


def unknown_tag(tag: str, allowed: Sequence[str]) -> ThreadError:
    return ThreadError(f"{tag} isn't one of the tags threads.tags allows: {', '.join(allowed)}.",
                       "use one of those, or add the tag to threads.tags in horkos.yaml.",
                       "threads.unknown-tag", 422, {"allowed": list(allowed)})  # fmt: skip


def too_many_tags(ref: str, count: int, max_tags: int) -> ThreadError:
    return ThreadError(f"That gives {ref} {count} tags, and threads.max_tags allows {max_tags}.",
                       "remove a tag first, or raise threads.max_tags in horkos.yaml.",
                       "threads.too-many-tags", 422, {"max_tags": max_tags})  # fmt: skip


BAD_TEXT = {"title": "threads.bad-title", "reason": "threads.bad-reason", "tag": "threads.bad-tag",
            "id": "threads.bad-id", "text": "messages.bad-text"}  # fmt: skip


def bad_text(what: str, fix: str, kind: str) -> ThreadError:
    """Text that broke a rule: `kind` is title, reason, tag, id or text."""
    return ThreadError(what, fix, BAD_TEXT[kind], 422)


def reason_required(thread: Thread, change: str, gerund: str) -> ThreadError:
    return ThreadError(f"{gerund} {thread.ref} needs a reason: threads.reason_required lists "
                       f"{change}.", "give a reason: --reason in the CLI, or reason in the "
                       "request body.", "threads.reason-required", 422)  # fmt: skip


def message_not_found(reference: str, prefix: str) -> ThreadError:
    return ThreadError(f"There's no message {_shown(reference)}.",
                       f"use a message's id, such as {prefix}-1042, or its number: horkos read "
                       "lists them.", "messages.not-found", 404)  # fmt: skip


def message_room_ended(room: Room) -> ThreadError:
    return ThreadError(f"{room.id} has ended, so it takes no new message.", ENDED_FIX,
                       "messages.room-ended", 409)  # fmt: skip


def thread_completed(thread: Thread) -> ThreadError:
    return ThreadError(f"{thread.ref} is completed, so it takes no new message.",
                       f"reopen it first: horkos threads reopen {thread.ref}.",
                       "messages.thread-completed", 409, {"thread": thread.ref})  # fmt: skip


def message_key_reused(message: str) -> ThreadError:
    return ThreadError(f"This Idempotency-Key posted {message}, with a different room, thread, "
                       "text or files.", "send a new key for a new message, and reuse a key only "
                       "to retry the same post.", "messages.key-reused", 409,
                       {"message": message})  # fmt: skip
