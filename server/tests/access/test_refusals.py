"""refusals.py: what each refusal says, and the summary that stops a flood filling the logs."""

from horkos.access import RefusalLog, refusal
from horkos.access.refusals import GUIDE, MAX_CLIENTS
from tests.log_kit import Logs


def test_each_refusal_names_the_fix() -> None:
    assert refusal("missing", 12).detail.endswith(f"From a script, see {GUIDE}.")
    assert "horkos open" in refusal("unknown", 12).detail
    assert refusal("expired", 3).detail == (
        "This browser session ended after 3 hours unused. Run horkos open to sign in again."
    )
    assert (refusal("in the URL", 12).status, refusal("token only", 12).status) == (400, 403)


def test_a_flood_of_refusals_is_summarised(logs: Logs) -> None:
    """A script hammering the room with a stale token can't fill the disk with log lines."""
    now = [0.0]
    log = RefusalLog(clock=lambda: now[0])
    for _ in range(500):
        log.record("unknown", "GET", "/api/x", "127.0.0.1")
    log.record("missing", "GET", "/api/x", "127.0.0.1")
    assert len(logs.events("auth.refused")) == 2
    assert logs.events("auth.refused_summary") == []
    now[0] = 61.0
    log.record("unknown", "GET", "/api/x", "127.0.0.1")
    (summary,) = logs.events("auth.refused_summary")
    assert summary["fields"] == {"counts": {"unknown": 500}, "total": 500}
    first = logs.events("auth.refused")[0]["fields"]
    assert first == {"reason": "unknown", "method": "GET", "path": "/api/x", "client": "127.0.0.1"}


def test_the_clients_remembered_are_bounded(logs: Logs) -> None:
    log = RefusalLog(clock=lambda: 0.0)
    for each in range(MAX_CLIENTS + 1):
        log.record("missing", "GET", "/", f"10.0.{each // 256}.{each % 256}")
    log.record("missing", "GET", "/", "10.0.0.0")
    assert len(logs.events("auth.refused")) == MAX_CLIENTS + 2
