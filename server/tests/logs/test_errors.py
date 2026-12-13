"""log_error: one error, logged once, with why, what it touched, what Horkos did, and the fix."""

import re

import pytest

from horkos.ledger import LedgerError
from horkos.logs import log_error, new_error_id
from horkos.logs.errors import MAX_CHAIN, cause_chain, error_object, fix_of, message_of, type_name
from horkos.logs.reader import error_of
from horkos.state import StateLocked
from tests.log_kit import Logs


class FixableError(Exception):
    def __init__(self, what: str, fixes: list[str]) -> None:
        super().__init__(what)
        self.what, self.fixes = what, fixes


def chained() -> BaseException:
    try:
        try:
            try:
                raise OSError(28, "No space left on device")
            except OSError as disk:
                raise LedgerError("The ledger can't be written.", code="ledger.cant-open") from disk
        except LedgerError as ledger:
            raise RuntimeError("The turn can't be recorded.") from ledger
    except RuntimeError as error:
        return error


def test_ids_are_8_hex_digits_and_differ() -> None:
    ids = {new_error_id() for _ in range(50)}
    assert len(ids) == 50
    assert all(re.fullmatch(r"[0-9a-f]{8}", each) for each in ids)


def test_the_chain_is_every_cause_in_order() -> None:
    chain = cause_chain(chained())
    assert [link["type"] for link in chain] == [
        "RuntimeError", "horkos.ledger.errors.LedgerError", "OSError"
    ]  # fmt: skip
    assert chain[2]["message"] == "[Errno 28] No space left on device"


def test_the_chain_follows_python_rules_for_context_and_notes() -> None:
    try:
        try:
            raise KeyError("a")
        except KeyError:
            raise ValueError("b")  # noqa: B904 - an implicit context, on purpose.
    except ValueError as error:
        error.add_note("while reading horkos.yaml")
        implicit = error
    assert [link["type"] for link in cause_chain(implicit)] == ["ValueError", "KeyError"]
    assert cause_chain(implicit)[0]["notes"] == ["while reading horkos.yaml"]
    implicit.__suppress_context__ = True
    assert len(cause_chain(implicit)) == 1


def test_a_loop_of_causes_ends() -> None:
    first, second = ValueError("a"), ValueError("b")
    first.__cause__, second.__cause__ = second, first
    assert len(cause_chain(first)) == 2
    long = ValueError("0")
    for index in range(1, 40):
        long = ValueError(str(index)).with_traceback(None)
        long.__cause__ = ValueError(str(index))
    assert len(cause_chain(long)) <= MAX_CHAIN


def test_type_message_and_fix_come_from_the_error() -> None:
    assert type_name(KeyError()) == "KeyError"
    assert type_name(StateLocked.__new__(StateLocked)) == "horkos.state.refusal.StateLocked"
    assert message_of(ValueError()) == "ValueError with no message."
    assert message_of(LedgerError("What.", "fix it.", code="ledger.missing")) == "What."
    assert fix_of(LedgerError("What.", "fix it.", code="ledger.missing")) == "fix it."
    assert fix_of(FixableError("What.", ["one", "two"])) == "one Or: two"
    assert fix_of(ValueError()) == ""


def test_the_error_object_answers_every_question() -> None:
    found = error_object(
        chained(), affected="the turn 4", action="stopped the turn", error_id="7f3a2c1b"
    )
    assert found == {
        "code": "internal.unexpected",
        "id": "7f3a2c1b",
        "type": "RuntimeError",
        "cause_chain": cause_chain(chained()),
        "affected": "the turn 4",
        "action": "stopped the turn",
        "fix": "run horkos logs --error 7f3a2c1b for what led up to it, then report it with the "
        "bug report form, https://github.com/horkoshq/horkos/issues/new?template=bug_report.yml, "
        "attaching the log files.",
        "docs": "https://horkoshq.github.io/horkos/reference/errors/#internal-unexpected",
    }


def test_log_error_logs_once_and_returns_the_id(logs: Logs) -> None:
    error = LedgerError("There's no ledger.", "run horkos serve.", code="ledger.missing")
    error_id = log_error(error, event="command.failed", affected="horkos ledger list",
                         action="stopped the command", ledger="/srv/ledger.db")  # fmt: skip
    line = logs.from_files("command.failed")  # The console leaves it to the command.
    assert (line["level"], line["message"]) == ("error", "There's no ledger.")
    assert line["fields"] == {"ledger": "/srv/ledger.db"}
    details = error_of(line)
    assert (details["id"], details["code"], details["fix"]) == (
        error_id,
        "ledger.missing",
        "run horkos serve.",
    )
    assert "LedgerError: There's no ledger." in str(details["traceback"])


def test_the_level_must_be_the_events_own() -> None:
    with pytest.raises(ValueError, match="registered at error, not warning"):
        log_error(ValueError("x"), event="request.failed", action="none", level="warning")
