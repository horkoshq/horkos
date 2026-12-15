"""How threads and messages are shown: their JSON, the list's order, and their tones."""

from horkos.files import FileBook
from horkos.ledger import StoredEvent
from horkos.output import ToneName
from horkos.rooms import EMPTY as NO_ROOMS
from horkos.rooms import Room, Stamp, Status
from horkos.threads import EMPTY, Thread, ThreadStatus
from horkos.threads.describe import (
    STATUS_TONES,
    etag,
    message_json,
    ordered,
    thread_json,
    tone,
)
from horkos.threads.model import main_of

OPENED = Stamp(1_796_893_200_000_000, "dana", "token")
ROOM = Room("R-2", 2, "Checkout", Status.ACTIVE, OPENED, OPENED, 400, 3)


def thread(id_: str, status: ThreadStatus = ThreadStatus.OPEN, revision: int = 10) -> Thread:
    return Thread("R-2", id_, id_.title(), status, (), OPENED, OPENED, revision)


def message(seq: int) -> StoredEvent:
    payload = {"room": "R-2", "thread": "checkout-api", "text": "The retry path needs a test.",
               "via": "token"}  # fmt: skip
    return StoredEvent(seq, 1_796_896_840_019_000, "messages:R-2/checkout-api", "message.posted",
                       1, "dana", payload)  # fmt: skip


def test_a_thread_as_json() -> None:
    found = Thread("R-2", "checkout-api", "Checkout API", ThreadStatus.OPEN, ("backend",), OPENED,
                   OPENED, 612)  # fmt: skip
    assert thread_json(found, message(1042), "M") == {
        "room": "R-2", "id": "checkout-api", "ref": "R-2/checkout-api", "title": "Checkout API",
        "status": "open", "tags": ["backend"], "main": False,
        "created": {"at": "2026-12-10T09:00:00.000000Z", "by": "dana", "via": "token",
                    "reason": None},
        "changed": {"at": "2026-12-10T09:00:00.000000Z", "by": "dana", "via": "token",
                    "reason": None},
        "revision": 612,
        "last_message": {"id": "M-1042", "at": "2026-12-10T10:00:40.019000Z", "by": "dana"},
    }  # fmt: skip
    assert thread_json(found, None, "M")["last_message"] is None
    assert etag(found) == '"612"'


def test_a_message_as_json_with_the_prefix_of_now() -> None:
    assert message_json(message(1042), "MSG", FileBook()) == {
        "id": "MSG-1042", "seq": 1042, "room": "R-2", "thread": "checkout-api", "by": "dana",
        "via": "token", "at": "2026-12-10T10:00:40.019000Z",
        "text": "The retry path needs a test.", "files": [],
    }  # fmt: skip


def test_main_is_built_from_its_room() -> None:
    main = main_of(ROOM, "Main")
    assert (main.ref, main.title, main.status, main.tags, main.main) == (
        "R-2/main", "Main", ThreadStatus.OPEN, (), True)  # fmt: skip
    assert (main.created, main.changed, main.revision) == (OPENED, OPENED, 3)


def test_the_list_order() -> None:
    """main first, then open, then completed; within each, the latest activity first: a message
    counts, so a busy old thread rises above a quiet new one."""
    main = main_of(ROOM, "Main")
    quiet, busy = thread("quiet", revision=50), thread("busy", revision=20)
    done_new, done_old = (thread("new", ThreadStatus.COMPLETED, 60),
                          thread("old", ThreadStatus.COMPLETED, 30))  # fmt: skip
    found = ordered([(done_old, None), (quiet, None), (busy, message(70)), (main, None),
                     (done_new, None), (thread("also-quiet", revision=50), None)])  # fmt: skip
    assert [t.id for t, _ in found] == ["main", "busy", "also-quiet", "quiet", "new", "old"]


def test_tones() -> None:
    assert STATUS_TONES == {ThreadStatus.OPEN: ToneName.GO, ThreadStatus.COMPLETED: ToneName.QUIET}
    assert tone(main_of(ROOM, "Main")) is ToneName.NEUTRAL
    assert tone(thread("x", ThreadStatus.COMPLETED)) is ToneName.QUIET


def test_a_thread_of_a_room_that_isnt_there_is_none() -> None:
    assert EMPTY.thread(NO_ROOMS.with_room(ROOM), "R-9", "main", "Main") is None
    assert EMPTY.thread(NO_ROOMS.with_room(ROOM), "R-2", "nope", "Main") is None
    assert EMPTY.counts() == {"open": 0, "completed": 0}
