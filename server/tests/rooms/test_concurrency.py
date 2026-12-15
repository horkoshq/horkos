"""One writer under load: 20 threads changing rooms at once, as the server's request threads do."""

import threading
from collections.abc import Callable
from pathlib import Path

from horkos.ledger import StoredEvent
from horkos.rooms import Outcome, RoomError, load_book
from tests.rooms import kit
from tests.rooms.kit import room_events

THREADS = 20
ROUNDS = 10


def test_twenty_threads_leave_a_history_that_replays_to_the_same_book(tmp_path: Path) -> None:
    """The danger: two threads deciding against the same book and both writing, so the ledger
    holds an impossible history, a number given twice, or a book the ledger doesn't rebuild."""
    results: list[Outcome | RoomError] = []
    keep = threading.Lock()
    with kit.service_in(tmp_path, max_active=1000) as service:
        service.handle(kit.create(title="Busy"))
        start = threading.Barrier(THREADS)

        def worker(index: int) -> None:
            start.wait()
            for round_ in range(ROUNDS):
                actions: list[Callable[[], Outcome]] = [
                    lambda: service.handle(kit.pause("R-1")),
                    lambda: service.handle(kit.resume("R-1")),
                    lambda: service.handle(kit.create(paused=index % 2 == 0)),
                    lambda: service.handle(kit.end("R-1")),  # No reason: always refused.
                ]
                try:
                    found: Outcome | RoomError = actions[(index + round_) % len(actions)]()
                except RoomError as error:
                    found = error
                with keep:
                    results.append(found)

        threads = [threading.Thread(target=worker, args=(n,)) for n in range(THREADS)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        assert not any(thread.is_alive() for thread in threads)
        events = room_events(service.store)
        assert load_book(service.store.reader) == service.book
        book = service.book

    assert len(results) == THREADS * ROUNDS
    changed = [each for each in results if isinstance(each, Outcome) and each.changed]
    refused = [each for each in results if isinstance(each, RoomError)]
    assert {each.code for each in refused} == {"rooms.reason-required"}
    assert len(events) == 1 + len(changed)  # The first room, then one event per change.
    assert sorted(book.numbers) == list(range(1, len(book.rooms) + 1))
    latest: dict[str, StoredEvent] = {each.stream: each for each in events}
    assert {room.id: room.revision for room in book.rooms.values()} == {
        stream.removeprefix("room:"): event.seq for stream, event in latest.items()
    }
