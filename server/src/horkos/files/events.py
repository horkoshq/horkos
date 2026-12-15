"""The file event in the ledger, its stream, payload and key, and ReplayError.

One stream per room, so a room's files are read through the stream index alone:

    files:R-2     every file recorded for R-2, each a file.uploaded

file.uploaded is at version 1, with `by` as the actor. Its payload, as recorded:

    file.uploaded  {"room": "R-2", "sha256": "9f86d081...0f00a08", "size": 48213,
                    "kind": "image", "media_type": "image/png", "name": "checkout bug.png",
                    "via": "token"}

It carries files.upload:<Idempotency-Key> when the request sent one. Its seq is the file's id:
F-1042 is the event at seq 1042, with files.id_prefix before it for display only. A record is
permanent: no event edits or removes one (deleting a room's content is P5.9-4's).
"""

from horkos.files.upload import Stored
from horkos.json_data import JsonData
from horkos.rooms import ReplayError as RoomReplayError

UPLOADED = "file.uploaded"
PREFIX = "file."
"""The prefix of every file event's type, for EventFilter."""
TYPES = frozenset({UPLOADED})
STREAM = "files:"
UPLOAD_KEY = "files.upload:"
VERSION = 1


def stream_for(room: str) -> str:
    """The stream of a room's files: files:R-2."""
    return STREAM + room


def upload_key(idempotency_key: str) -> str:
    """The ledger key of an upload sent with an Idempotency-Key."""
    return UPLOAD_KEY + idempotency_key


def payload(room: str, stored: Stored, via: str) -> dict[str, JsonData]:
    return {"room": room, "sha256": stored.sha256, "size": stored.size, "kind": stored.kind,
            "media_type": stored.media_type, "name": stored.name, "via": via}  # fmt: skip


class ReplayError(RoomReplayError):
    """A file history Horkos refuses to guess at: the event's `seq` and what was wrong with it.
    The server won't start on one (files.bad-history). A kind of the rooms' ReplayError, since
    files are a book of a room (ADR-0011), so whatever stops on one stops on both."""

    code = "files.bad-history"

    def __init__(self, seq: int, problem: str) -> None:
        super().__init__(seq, problem)
        self.what = f"The ledger's file history is impossible at event {seq}: {problem}."
        self.fix = (
            "run horkos ledger check, and report the event's seq with the bug report form: "
            "Horkos never guesses which files a room holds."
        )
        self.args = (self.what,)
