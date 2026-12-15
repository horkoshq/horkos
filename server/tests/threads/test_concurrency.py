"""One lock for a room's books under load (ADR-0011): 20 threads posting to a room while another
ends it, as the server's request threads would."""

import threading
from pathlib import Path

from horkos.rooms import Create, End, load_book
from horkos.threads import Outcome, ThreadError, load_threads
from tests.threads import kit

THREADS = 20
ROUNDS = 10


def test_no_post_lands_after_its_room_ended(tmp_path: Path) -> None:
    """The danger: a post decided while the room was active, committed after room.ended. With a
    lock of its own, the thread service could interleave so; under the room's lock it can't."""
    results: list[Outcome | ThreadError] = []
    keep = threading.Lock()
    underway = threading.Event()
    with kit.books_in(tmp_path) as books:
        books.rooms.handle(Create(**kit.WHO))
        books.threads.handle(kit.open_thread("R-1", "Busy"))
        start = threading.Barrier(THREADS + 1)

        def poster(index: int) -> None:
            start.wait()
            for round_ in range(ROUNDS):
                thread = "main" if (index + round_) % 2 else "busy"
                try:
                    found: Outcome | ThreadError = books.threads.handle(
                        kit.post("R-1", thread, f"{index}.{round_}"))  # fmt: skip
                except ThreadError as error:
                    found = error
                with keep:
                    results.append(found)
                    if len(results) >= THREADS * ROUNDS // 4:
                        underway.set()

        def ender() -> None:
            start.wait()
            underway.wait(60)  # A quarter of the posts are in; the rest race the end.
            books.rooms.handle(End(**kit.WHO, room="R-1", reason="Done"))

        workers = [threading.Thread(target=poster, args=(n,)) for n in range(THREADS)]
        workers.append(threading.Thread(target=ender))
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(60)
        assert not any(worker.is_alive() for worker in workers)
        events = kit.every_event(books.store)
        rooms = load_book(books.store.reader)
        assert rooms == books.rooms.book
        assert load_threads(books.store.reader, rooms) == books.threads.book

    ended = next(event.seq for event in events if event.type == "room.ended")
    posts = [event for event in events if event.type == "message.posted"]
    assert all(event.seq < ended for event in posts)
    assert len(results) == THREADS * ROUNDS
    posted = [each for each in results if isinstance(each, Outcome)]
    refused = [each for each in results if isinstance(each, ThreadError)]
    assert {each.code for each in refused} == {"messages.room-ended"}
    assert len(posted) >= THREADS * ROUNDS // 4
    assert all(each.changed for each in posted)
    assert len(posted) == len(posts)
    print(
        f"concurrency: {len(posted)} posted before room.ended at seq {ended}, "
        f"{len(refused)} refused with messages.room-ended"
    )
