"""The rooms' error codes, rooms.*: the API, horkos rooms, and the server's start. See
docs/reference/rooms.md, whose problems section matches these.
"""

from horkos.errors.entry import REPORT, ErrorCode, entry

LIST = "run horkos rooms --all to list every room, with its id and number."

# fmt: off
ROOM_ENTRIES: tuple[tuple[str, ErrorCode], ...] = (
    entry("rooms.not-found", "No room has that id or number", "A room is named by its id, "
          "such as R-3, in any case, or by its number alone, and none matches. There's no fuzzy "
          "match.", ("A typo in the id.", "A number no room has yet."), (LIST,)),
    entry("rooms.ended", "The room has ended", "An ended room is finished for good and kept to "
          "read: it can be renamed, but never paused or resumed. There's no reopening.",
          ("The room was ended, by you or in another window.",),
          ("open a new room with horkos rooms new.",)),
    entry("rooms.too-many-active", "Too many rooms would be active",
          "Opening an active room, or resuming one, would make more rooms active than "
          "rooms.max_active allows. From P1.8 each active room runs a session for every agent.",
          ("Another room is active.", "rooms.max_active was lowered."),
          ("pause or end an active room first.", "open the room paused, with --paused.",
           "raise rooms.max_active in horkos.yaml, then restart the server.")),
    entry("rooms.changed", "The room changed since it was read", "A change sent with If-Match "
          "named a revision the room has moved past, so it was refused rather than applied to a "
          "stale view. The problem detail holds the current revision.",
          ("Someone changed the room in another window or program.",),
          ("reload the room, check it, and decide again.",)),
    entry("rooms.key-reused", "The Idempotency-Key was used for another request", "A retried "
          "creation must send the same title and paused as the first. This key opened a room "
          "with a different title or status.", ("A client reused a key for a new room.",),
          ("send a new key for each new room.",)),
    entry("rooms.bad-title", "The title can't be used", "A title is one line of 1 to "
          "rooms.title_max_chars characters, after whitespace is collapsed, with no control "
          "characters or bidirectional controls, which can make text read differently from what "
          "it holds.", ("An empty or long title.", "A title pasted with a hidden control "
          "character, such as U+202E."), ("send a shorter title, typed again by hand.",)),
    entry("rooms.bad-reason", "The reason can't be used", "A reason is one line of 1 to "
          "rooms.reason_max_chars characters, with no control characters or bidirectional "
          "controls.", ("An empty or long reason.", "A hidden control character."),
          ("send a shorter reason, typed again by hand.",)),
    entry("rooms.reason-required", "The change needs a reason", "rooms.reason_required lists "
          "this change, so it's recorded only with a reason.", ("No --reason was given, and "
          "there's no terminal to ask in.",), ("give one with --reason.",
          "or remove the change from rooms.reason_required in horkos.yaml.")),
    entry("rooms.bad-history", "The ledger's room history is impossible", "The room events in "
          "the ledger can't have happened, such as a change to a room that was never opened, so "
          "the server won't start: Horkos never guesses a room's state.",
          ("A tool other than Horkos wrote to the ledger.", "A bug in Horkos."),
          ("run horkos ledger check.", f"report the event's seq with the bug report form, "
           f"{REPORT}."), "bug"),
)
# fmt: on
