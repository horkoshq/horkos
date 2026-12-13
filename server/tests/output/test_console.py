from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
import typer

from horkos.output import (
    ColorMode,
    Console,
    ExitCode,
    Settings,
    ToneName,
    state,
    state_item,
    tone_item,
)

if TYPE_CHECKING:
    from conftest import FakeStream, StreamFactory


def console(
    stream: StreamFactory,
    settings: Settings | None = None,
    tty: bool = False,
    encoding: str = "utf-8",
) -> tuple[Console, FakeStream, FakeStream]:
    out, err = stream(tty=tty, encoding=encoding), stream(tty=tty, encoding=encoding)
    return Console(settings, command="test", stdout=out, stderr=err, environ={}), out, err


def status_rows() -> list[object]:
    return [
        state_item(state("unit", "ready-for-go"), "u-141", "7d0e44f19b2c", "Retry-After on 429"),
        state_item(state("unit", "in-review"), "u-145", "e72b0f9c1aa", "Queue paging"),
        state_item(state("unit", "changes-needed"), "u-146", "1c3d5e7f9", "Guard policy guide"),
        state_item(state("unit", "stopped"), "u-139", "0d9e8f7a6", "Drop legacy column"),
    ]


def test_item_lines_align_with_spaces_as_in_the_design_guide(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream)
    out.items(status_rows())  # type: ignore[arg-type]
    out.summary("2 units ready for GO.", "horkos go T-18", "to confirm")
    assert stdout.getvalue() == (
        "\u25ce Ready for GO     u-141  7d0e44f19  Retry-After on 429\n"
        "~ In review        u-145  e72b0f9c1  Queue paging\n"
        "! Changes needed   u-146  1c3d5e7f9  Guard policy guide\n"
        "\u2717 Stopped          u-139  0d9e8f7a6  Drop legacy column\n"
        "\n"
        "2 units ready for GO. Run horkos go T-18 to confirm.\n"
    )
    assert "\t" not in stdout.getvalue()


def test_ascii_symbols_are_padded_to_line_up(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream, Settings(ascii=True))
    out.items(status_rows())  # type: ignore[arg-type]
    assert stdout.getvalue().splitlines() == [
        "[go?] Ready for GO     u-141  7d0e44f19  Retry-After on 429",
        "[~]   In review        u-145  e72b0f9c1  Queue paging",
        "[!]   Changes needed   u-146  1c3d5e7f9  Guard policy guide",
        "[x]   Stopped          u-139  0d9e8f7a6  Drop legacy column",
    ]


def test_a_stream_that_is_not_utf8_gets_ascii_symbols(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream, encoding="cp1252")
    out.item(tone_item(ToneName.GO, "checkout", title="clean"))
    assert stdout.getvalue() == "[ok] checkout   clean\n"


def test_colour_marks_the_symbol_and_label_bold_for_solid_and_dim_for_quiet(
    stream: StreamFactory,
) -> None:
    out, stdout, _ = console(stream, Settings(color=ColorMode.ALWAYS))
    out.items(
        [
            state_item(state("unit", "go-given"), "u-1", "a3f9c21e0", "Done"),
            state_item(state("turn", "dropped"), "T-2", "b3f9c21e0", "Gone"),
        ]
    )
    assert stdout.getvalue().splitlines() == [
        "\x1b[1;32m\u2713\x1b[0m \x1b[1;32mGO given\x1b[0m   u-1  a3f9c21e0  Done",
        "\x1b[2m\u00b7\x1b[0m \x1b[2mDropped\x1b[0m    T-2  b3f9c21e0  Gone",
    ]


def test_no_colour_by_default_off_a_terminal(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream)
    out.item(tone_item(ToneName.DANGER, "port", title="8787 in use"))
    out.summary("Done.", "horkos status")
    assert "\x1b" not in stdout.getvalue()
    out, stdout, _ = console(stream, tty=True)
    out.summary("Done.", "horkos status")
    assert stdout.getvalue() == "Done. Run \x1b[36mhorkos status\x1b[0m.\n"


def test_item_details_and_short_rows(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream)
    first = tone_item(ToneName.DANGER, "a.lock", "x", title="cmd")
    out.items([first.__class__(first.tone, ("b",), "t", ("line\x1b[2J one",))])
    out.items([first, tone_item(ToneName.GO, "b", title="t2")])
    assert stdout.getvalue().splitlines() == [
        "\u2717 b   t",
        "    line[2J one",
        "\u2717 a.lock   x  cmd",
        "\u2713 b           t2",
    ]


def test_heading_has_a_blank_line_before_it_unless_first(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream)
    out.heading("Push turn T-18 on main")
    out.item(tone_item(ToneName.READY, "Ready"))
    out.heading("Units")
    assert stdout.getvalue() == "Push turn T-18 on main\n\u25ce Ready\n\nUnits\n"


def test_quiet_keeps_only_what_needs_attention(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream, Settings(quiet=True))
    out.heading("Checks")
    out.items(
        [
            tone_item(ToneName.GO, "checkout"),
            tone_item(ToneName.ATTENTION, "tracker"),
            tone_item(ToneName.DANGER, "port"),
            tone_item(ToneName.NEUTRAL, "other"),
        ]
    )
    out.summary("All good.")
    assert stdout.getvalue() == "! tracker\n\u2717 port\n"


def test_error_and_fix_go_to_stderr_and_fail_exits(stream: StreamFactory) -> None:
    out, stdout, stderr = console(stream)
    with pytest.raises(typer.Exit) as raised:
        out.fail(
            "1 check failed.",
            "stop pid 4411 or set server.port in horkos.yaml.",
            error_code="server.port-in-use",
        )
    assert raised.value.exit_code == ExitCode.FAILED
    assert stdout.getvalue() == ""
    assert stderr.getvalue() == (
        "error: 1 check failed.\nfix: stop pid 4411 or set server.port in horkos.yaml.\n"
        "code: server.port-in-use\n"
    )
    out.error("a\nforged line", ["one", "two"])
    assert stderr.getvalue().splitlines()[-3:] == [
        "error: aforged line",
        "fix: one",
        "fix: two",
    ]
    with pytest.raises(typer.Exit) as raised:
        out.fail("bad config", "fix it", ExitCode.CONFIG, error_code="config.cant-edit")
    assert raised.value.exit_code == 3


def test_finish_prints_the_summary_or_the_error(stream: StreamFactory) -> None:
    out, stdout, stderr = console(stream)
    out.finish(ok=True, summary="All passed.")
    assert stdout.getvalue() == "All passed.\n"
    with pytest.raises(typer.Exit):
        out.finish(ok=False, summary="1 failed.", fix="fix it.")
    assert stderr.getvalue() == "error: 1 failed.\nfix: fix it.\n"


def test_json_collects_items_and_prints_one_document(stream: StreamFactory) -> None:
    out, stdout, stderr = console(stream, Settings(json=True, color=ColorMode.ALWAYS))
    out.heading("Units")
    out.items([state_item(state("unit", "ready-for-go"), "u-141", "7d0e44f19b2", "Retry")])
    out.item(tone_item(ToneName.ATTENTION, title="a note"), err=True)
    out.summary("ignored in JSON")
    with pytest.raises(typer.Exit):
        out.finish(ok=False, summary="1 \u2717 failed.", fix="fix it.", extra={"turn": "T-18"})
    assert stderr.getvalue() == "! a note\n"
    raw = stdout.getvalue()
    assert raw.isascii()
    assert "\x1b" not in raw
    assert json.loads(raw) == {
        "command": "test",
        "ok": False,
        "items": [
            {
                "tone": "ready",
                "group": "unit",
                "state": "ready-for-go",
                "id": "u-141",
                "sha": "7d0e44f19b2",
                "title": "Retry",
            }
        ],
        "summary": "1 \u2717 failed.",
        "fix": ["fix it."],
        "turn": "T-18",
    }


def test_json_finish_when_it_passes(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream, Settings(json=True))
    out.items([state_item(state("severity", "low"))])
    out.finish(ok=True, summary="ok", fix="unused")
    assert json.loads(stdout.getvalue()) == {
        "command": "test",
        "ok": True,
        "items": [{"tone": "neutral", "group": "severity", "state": "low"}],
        "summary": "ok",
    }


def test_facts_align_label_columns_and_wrap_the_last_one(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream)
    long = "The agent's role file: Markdown that tells it what it does. " * 2
    out.facts([("Key", "agents[0].role"), ("Meaning", long.strip()), ("Default", "")])
    assert stdout.getvalue() == (
        "Key       agents[0].role\n"
        "Meaning   The agent's role file: Markdown that tells it what it does. The\n"
        "          agent's role file: Markdown that tells it what it does.\n"
        "Default\n"
    )
    out, stdout, _ = console(stream)
    out.facts([("server.port", "8800", "horkos.yaml:12:3"), ("engine.kind", "fake", "default")])
    assert stdout.getvalue() == (
        "server.port   8800  horkos.yaml:12:3\nengine.kind   fake  default\n"
    )


def test_facts_dim_the_label_in_colour_and_print_nothing_with_json(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream, Settings(color=ColorMode.ALWAYS))
    out.facts([("Key", "server.port")])
    assert stdout.getvalue() == "\x1b[2mKey\x1b[0m   server.port\n"
    out, stdout, _ = console(stream, Settings(json=True))
    out.facts([("Key", "server.port")])
    assert stdout.getvalue() == ""


DIFF = "--- a (now)\n+++ a (after)\n@@ -1,2 +1,2 @@\n kept\n-old\x1b[2J\n+new"


def test_diff_paints_added_lines_go_and_removed_lines_danger(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream, Settings(color=ColorMode.ALWAYS))
    out.diff(DIFF)
    assert stdout.getvalue().splitlines() == [
        "--- a (now)",
        "+++ a (after)",
        "@@ -1,2 +1,2 @@",
        " kept",
        "\x1b[31m-old[2J\x1b[0m",
        "\x1b[32m+new\x1b[0m",
    ]


def test_diff_is_plain_without_colour_and_absent_with_json(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream)
    out.diff(DIFF)
    assert stdout.getvalue() == DIFF.replace("\x1b", "") + "\n"  # Control characters go.
    out, stdout, _ = console(stream, Settings(json=True))
    out.diff(DIFF)
    assert stdout.getvalue() == ""


def test_stream_writes_text_as_it_comes_keeping_line_breaks(stream: StreamFactory) -> None:
    out, stdout, _ = console(stream)
    out.stream("Looking")
    out.stream(" at it\nnow\x1b[2J")
    assert stdout.getvalue() == "Looking at it\nnow[2J"  # Control characters go, breaks stay.


@pytest.mark.parametrize("settings", [Settings(json=True), Settings(quiet=True)])
def test_stream_is_silent_with_json_or_quiet(stream: StreamFactory, settings: Settings) -> None:
    out, stdout, _ = console(stream, settings)
    out.stream("Looking")
    assert stdout.getvalue() == ""
