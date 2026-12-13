"""horkos fake run: each event's line, --json, standard input, a script's problems, exit codes."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from horkos.cli import app
from horkos.engines import ToolCall, ToolCallStarted
from horkos.engines.fake import FakeScript, parse_script
from horkos.engines.fake.commands import event_data, script_tools
from horkos.output import TRY_AND_TEST
from horkos.output.commands import home_commands

runner = CliRunner()
TOOL_SCRIPT = """\
rules:
  - when: {text_contains: look up}
    then:
      - say: "Let me check."
      - call: lookup
        arguments: {query: "{input}"}
      - notify: "Checked."
        level: warning
      - say: "It says: {last_result}"
  - when: {turn: 2}
    then:
      - fail: rate_limited
        message: "Slow down."
        retry_after: 2
  - when: {turn: 3}
    then:
      - fail: invalid_request
        message: "Sign in again."
"""


def fake_run(tmp_path: Path, script: str, *args: str, stdin: str | None = None) -> list[str]:
    """Run horkos fake run on `script`, instantly, and give its output's lines."""
    path = tmp_path / "fake.yaml"
    path.write_text(script, encoding="utf-8")
    result = runner.invoke(app, ["fake", "run", str(path), "--time-scale", "0", *args], stdin)
    assert result.exit_code == 0, result.output
    return result.stdout.splitlines()


def test_each_event_has_its_line(tmp_path: Path) -> None:
    lines = fake_run(tmp_path, TOOL_SCRIPT, "--text", "Please look up Acme.", "--text", "Again?")
    assert lines == [
        "· turn          1: Please look up Acme.",
        "Let me check.",
        '~ tool          lookup {"query": "Please look up Acme."}',
        "✓ result        (fake tool) lookup was called",
        "! notice        Checked.",
        "It says: (fake tool) lookup was called",
        "✓ completed     17 in (0 cached), 13 out, $0.000138 on fake-balanced",
        "· turn          2: Again?",
        "✗ failed        rate_limited: Slow down. (retryable, retry after 2 s)",
    ]


def test_a_failure_that_isnt_retryable_says_so(tmp_path: Path) -> None:
    lines = fake_run(tmp_path, TOOL_SCRIPT, "--text", "a", "--text", "b", "--text", "c")
    assert lines[-1] == "✗ failed        invalid_request: Sign in again. (not retryable)"


def test_a_notice_and_a_turn_with_no_message(tmp_path: Path) -> None:
    script = "default:\n  - notify: Thinking.\n  - silent\n"
    assert fake_run(tmp_path, script, "--text", "hi", "--model", "fake-deep") == [
        "· turn          1: hi",
        "~ notice        Thinking.",
        "✓ completed     13 in (0 cached), 0 out, $0.00013 on fake-deep",
    ]


def test_each_line_of_standard_input_is_a_turn(tmp_path: Path) -> None:
    lines = fake_run(
        tmp_path,
        "default: [{say: '{agent} {turn}: {input}'}]\n",
        "--agent",
        "builder",
        stdin="first\n\n  \nsecond\n",
    )
    assert [line for line in lines if not line.startswith(("·", "✓"))] == [
        "builder 1: first",
        "builder 2: second",
    ]


def test_json_prints_one_object_per_event(tmp_path: Path) -> None:
    lines = fake_run(tmp_path, TOOL_SCRIPT, "--json", "--text", "look up", "--text", "b")
    events = [json.loads(line) for line in lines]
    assert [event["event"] for event in events] == [
        *["text_delta"] * 3, "message_done", "tool_call_started", "tool_call_finished", "notice",
        *["text_delta"] * 7, "message_done", "turn_ended", "turn_failed",
    ]  # fmt: skip
    assert events[0] == {"turn": 1, "event": "text_delta", "text": "Let"}
    assert events[4]["call"] == {
        "id": "call-1",
        "name": "lookup",
        "arguments": {"query": "look up"},
    }
    assert events[-2]["usage"]["cost_usd"] == "0.000132"
    assert events[-1]["turn"] == 2
    assert events[-1]["error"]["retry_after"] == 2


def test_json_holds_lists_and_costs_as_json_can() -> None:
    call = ToolCall(id="call-1", name="lookup", arguments={"tags": ["a", ["b"]]})
    assert event_data(3, ToolCallStarted(call=call)) == {
        "turn": 3,
        "event": "tool_call_started",
        "call": {"id": "call-1", "name": "lookup", "arguments": {"tags": ["a", ["b"]]}},
    }


def test_a_tool_name_a_tool_cant_have_is_left_undeclared(tmp_path: Path) -> None:
    script = "default:\n  - call: look up\n"
    lines = fake_run(tmp_path, script, "--text", "hi")
    assert lines[2].startswith("✗ result        ")
    assert [
        tool.name for tool in script_tools(parse_script({"default": [{"call": "lookup"}]}))
    ] == ["lookup"]
    assert script_tools(FakeScript()) == ()


def test_a_script_with_problems_lists_them_and_exits_3(tmp_path: Path) -> None:
    (tmp_path / "fake.yaml").write_text("rules:\n  - when: {turn: 0}\n    then: [shout]\n")
    result = runner.invoke(app, ["fake", "run", str(tmp_path / "fake.yaml"), "--text", "hi"])
    assert result.exit_code == 3
    assert "rules[0].when.turn" in result.stdout
    assert "rules[0].then[0]" in result.stdout
    assert result.stderr.splitlines() == [
        f"error: 2 problems in {tmp_path / 'fake.yaml'}.",
        f"fix: correct each problem, then run horkos fake run {tmp_path / 'fake.yaml'} again.",
    ]


def test_a_missing_script_exits_3(tmp_path: Path) -> None:
    result = runner.invoke(app, ["fake", "run", str(tmp_path / "none.yaml"), "--text", "hi"])
    assert result.exit_code == 3
    assert result.stderr.startswith("error: The script couldn't be loaded.\n")


@pytest.mark.parametrize(
    ("option", "message"),
    [
        (["--agent", "Not An Id"], "error: agent_id "),
        (
            ["--effort", "max"],
            "error: The fake engine's efforts are low, medium and high: not max.",
        ),
    ],
)
def test_a_bad_option_exits_2(tmp_path: Path, option: list[str], message: str) -> None:
    (tmp_path / "fake.yaml").write_text("default: [silent]\n")
    result = runner.invoke(
        app, ["fake", "run", str(tmp_path / "fake.yaml"), *option, "--text", "hi"]
    )
    assert result.exit_code == 2
    assert result.stderr.startswith(message)
    assert result.stderr.endswith(
        "fix: check --agent, --model and --effort.\ncode: engine.spec-refused\n"
    )


def test_it_is_on_the_home_screen() -> None:
    entries = [entry for entry in home_commands() if entry.group == TRY_AND_TEST]
    assert "horkos fake run <script>" in [entry.usage for entry in entries]


def test_the_engine_package_imports_only_the_standard_library() -> None:
    code = (
        "import sys, horkos.engines.fake\n"
        "loaded = {name.split('.')[0] for name in sys.modules}\n"
        "print(sorted(loaded & {'typer', 'pydantic', 'ruamel', 'click', 'rich'}))"
    )
    command = [sys.executable, "-c", code]  # Our own code, with this Python.
    result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)  # noqa: S603
    assert result.stdout == "[]\n"
