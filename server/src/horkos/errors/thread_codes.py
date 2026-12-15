"""The threads' and messages' error codes, threads.* and messages.*: the API, horkos threads,
horkos post and horkos read, and the server's start. See docs/reference/threads.md, whose
problems section matches these.
"""

from horkos.errors.entry import REPORT, ErrorCode, entry

LIST = "run horkos threads --room <room> --all to list a room's threads, with their ids."
ENDED = "an ended room stays for the record: read it, or open a new room with horkos rooms new."
TEXT = (
    "with no control characters or bidirectional controls, which can make text read "
    "differently from what it holds."
)

# fmt: off
THREAD_ENTRIES: tuple[tuple[str, ErrorCode], ...] = (
    entry("threads.not-found", "The room has no thread by that id", "A thread is named by its "
          "id inside its room, such as checkout-api, in any case, or as R-2/checkout-api. main "
          "is always there. There's no fuzzy match.", ("A typo in the id.",
          "The thread is in another room."), (LIST,)),
    entry("threads.changed", "The thread changed since it was read", "A change sent with "
          "If-Match named a revision the thread has moved past: it was renamed, retagged, "
          "completed or reopened since. Posting never moves it. The problem detail holds the "
          "current revision.", ("Someone changed the thread in another window or program.",),
          ("reload the thread, check it, and decide again.",)),
    entry("threads.room-ended", "The room has ended", "An ended room is kept to read: none of "
          "its threads can be opened, renamed, tagged, completed or reopened.",
          ("The room was ended, by you or in another window.",), (ENDED,)),
    entry("threads.main-fixed", "The main thread can't be changed", "The thread main is the "
          "room's own conversation: every room has it, open, and it's a rule, not a record. It "
          "can't be renamed, tagged, "
          "completed or reopened. Its title is threads.main_title.", ("A change sent to main by "
          "mistake.",), ("open a thread for one topic; main is the room's own conversation.",
          "change threads.main_title in horkos.yaml to retitle main in every room.")),
    entry("threads.id-taken", "The room has a thread with that id", "A thread id is unique in "
          "its room forever, completed threads included, since its messages' stream names it. "
          "A given id is never changed silently.", ("A thread with that id was opened before.",),
          ("give another id.", "leave the id out to have one made from the title.")),
    entry("threads.key-reused", "The Idempotency-Key opened another thread", "A retried "
          "opening must send the same room, title, id and tags as the first.",
          ("A client reused a key for a new thread.",), ("send a new key for each new thread.",)),
    entry("threads.too-many-open", "Too many threads would be open", "Opening or reopening a "
          "thread would make more threads open in the room than threads.max_open allows, main "
          "included. Lowering it never completes a thread.", ("Many topics are open at once.",
          "threads.max_open was lowered."), ("complete a thread whose topic is done.",
          "raise threads.max_open in horkos.yaml, then restart the server.")),
    entry("threads.unknown-tag", "The tag isn't in the team's vocabulary", "threads.tags lists "
          "the tags a thread may carry, and an added tag isn't one of them. Tags a thread "
          "already has are kept when the list changes.", ("A typo in the tag.",
          "A tag the team hasn't agreed on yet."), ("use one of the tags the problem names.",
          "add the tag to threads.tags in horkos.yaml, then restart the server.")),
    entry("threads.too-many-tags", "The thread would carry too many tags", "A thread carries at "
          "most threads.max_tags tags. Removing tags always works.", ("Tags added to a thread "
          "that has many.",), ("remove a tag in the same change.",
          "raise threads.max_tags in horkos.yaml.")),
    entry("threads.bad-title", "The title can't be used", "A title is one line of 1 to "
          "threads.title_max_chars characters, after whitespace is collapsed, " + TEXT,
          ("An empty or long title.", "A title pasted with a hidden control character, such as "
          "U+202E."), ("send a shorter title, typed again by hand.",)),
    entry("threads.bad-reason", "The reason can't be used", "A reason is one line of 1 to "
          "threads.reason_max_chars characters, " + TEXT, ("An empty or long reason.",
          "A hidden control character."), ("send a shorter reason, typed again by hand.",)),
    entry("threads.bad-tag", "The tag can't be used", "A tag is lowercase letters and digits in "
          "words joined by single hyphens, 1 to 24 characters, such as backend.",
          ("Capitals, spaces or other punctuation in a tag.",), ("send the tag in that shape.",)),
    entry("threads.bad-id", "The thread id can't be used", "A thread id is lowercase letters and "
          "digits in words joined by single hyphens, up to threads.id_max_chars characters. "
          "main is every room's first thread.", ("Capitals, spaces or punctuation in the id.",
          "The id main."), ("send an id in that shape.",
          "leave the id out to have one made from the title.")),
    entry("threads.reason-required", "The change needs a reason", "threads.reason_required "
          "lists this change, so it's recorded only with a reason.", ("No --reason was given.",),
          ("give one with --reason.",
           "or remove the change from threads.reason_required in horkos.yaml.")),
    entry("threads.bad-history", "The ledger's thread history is impossible", "The thread "
          "events in the ledger can't have happened, such as a change to a thread that was "
          "never opened, so the server won't start: Horkos never guesses a thread's state.",
          ("A tool other than Horkos wrote to the ledger.", "A bug in Horkos."),
          ("run horkos ledger check.", f"report the event's seq with the bug report form, "
           f"{REPORT}."), "bug"),
    entry("threads.which-room", "The command can't tell which room", "A thread command "
          "without --room is for the only active room, and there are none or several, or "
          "--room names another room than the thread does, as R-2/checkout-api.",
          ("Several rooms are active.", "Every room is paused or ended."),
          ("give the room with --room, or name the thread as <room>/<thread>.",)),
    entry("messages.not-found", "There's no message with that id", "A message is named by its "
          "id, the prefix and its number, such as M-1042, in any case, or by the number alone. "
          "The number is the seq of a message.posted event.", ("A typo in the id.",
          "The number of an event that isn't a message."), ("run horkos read to list a "
          "thread's messages, with their ids.",)),
    entry("messages.room-ended", "The room has ended", "An ended room takes no new message, even "
          "in main. Its messages stay, to read.", ("The room was ended, by you or in another "
          "window, as the message was sent.",), (ENDED,)),
    entry("messages.thread-completed", "The thread is completed", "A completed thread keeps its "
          "messages and takes no new one until it's reopened.", ("The thread's topic was marked "
          "done.",), ("reopen it with horkos threads reopen <room>/<thread>, then post again.",
          "post in main or another open thread.")),
    entry("messages.key-reused", "The Idempotency-Key posted another message", "A retried post "
          "must send the same room, thread, text and files, in the same order, as the first.",
          ("A client reused a key for a new message.",), ("send a new key for each new message.",)),
    entry("messages.bad-text", "The message can't be posted", "A message is 1 to "
          "messages.max_chars characters after blank edges and trailing spaces are trimmed, "
          "with no control character but tab and newline, and no bidirectional control: ESC and "
          "the C1 controls start terminal escape sequences, and a bidi control makes text read "
          "differently from what it holds.", ("An empty or long message.",
          "Text pasted from a terminal, holding its colour codes."),
          ("remove the character the problem names, or shorten the message.",)),
    entry("messages.too-many-files", "The message attaches too many files", "A message "
          "attaches at most messages.max_files files, 10 by default; 0 turns attachments off.",
          ("Many screenshots in one post.", "messages.max_files is 0 on this server."),
          ("post the rest in another message.",
           "raise messages.max_files in horkos.yaml, then restart the server.")),
    entry("messages.unknown-file", "There's no file by that id to attach", "A message attaches "
          "files already uploaded to its room, each named by its id, such as F-1042, in any "
          "case, or by its number alone. A file is uploaded first, then attached.",
          ("The file wasn't uploaded yet, or its upload was refused.", "A typo in the id."),
          ("upload it to the room first (POST /api/rooms/<room>/files), then attach the id it "
           "returns.",)),
    entry("messages.duplicate-file", "The message attaches a file twice", "Each file is attached "
          "once per message. F-1042 and 1042 name the same file.", ("The same id sent twice, "
          "once with its prefix and once without.",), ("attach each file once.",)),
    entry("messages.file-elsewhere", "The file belongs to another room", "A message attaches only "
          "its own room's files, so each room's content stays its own. The problem detail holds "
          "the file and the room it belongs to.", ("The id of a file uploaded to another room.",),
          ("upload it to this room, then attach the new id.",)),
)
# fmt: on
