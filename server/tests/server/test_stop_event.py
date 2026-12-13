"""stop_event.py: the named stop event `horkos stop` sets on Windows, set from this process the way
`horkos stop` sets it from its own. Its name is checked on every system."""

import os
import sys
import threading

import pytest

from horkos.server.stop_event import event_name

WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="named events are Windows'")


def test_the_name_is_in_the_session_namespace() -> None:
    assert event_name(48213) == "Local\\horkos-stop-48213"
    assert event_name() == f"Local\\horkos-stop-{os.getpid()}"


@WINDOWS_ONLY
def test_setting_the_event_calls_back_once() -> None:  # pragma: no cover - Windows only
    from horkos.server.stop_event import StopEvent, set_stop_event

    called = threading.Event()
    event = StopEvent(called.set)
    try:
        assert event.name == event_name()
        assert set_stop_event(event.name)
        assert called.wait(10)
    finally:
        event.close()
    assert not set_stop_event(event.name)  # Gone with its last handle.


@WINDOWS_ONLY
def test_closing_without_a_request_never_calls_back() -> None:  # pragma: no cover - Windows only
    from horkos.server.stop_event import StopEvent, set_stop_event

    called = threading.Event()
    StopEvent(called.set).close()
    assert not called.is_set()
    assert not set_stop_event(event_name(0))  # No such event: nothing is set.


@pytest.mark.skipif(sys.platform == "win32", reason="checks the refusal off Windows")
def test_the_windows_ways_in_refuse_other_systems() -> None:
    from horkos.server.stopping import StopRequest
    from horkos.server.windows_stops import windows_stops

    with pytest.raises(OSError, match="Windows only"), windows_stops(StopRequest(10), print):
        pass  # pragma: no cover - never reached
