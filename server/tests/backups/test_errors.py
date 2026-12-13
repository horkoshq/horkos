"""BackupError and its two named kinds: what each says, its fix and code, and how fail() ends a
command with it."""

import io
import json

import pytest
import typer

from horkos.backups.errors import BackupError, RestoreFailed, VerifyFailed, fail
from horkos.errors import CATALOGUE
from horkos.output import Console, ExitCode, Settings


def test_a_backup_error_keeps_what_fix_and_code_and_fails_by_default() -> None:
    error = BackupError("The backup failed: no room.", "free some space.", code="backup.failed")
    assert str(error) == "The backup failed: no room."
    assert (error.what, error.fix, error.code) == (
        "The backup failed: no room.",
        "free some space.",
        "backup.failed",
    )
    assert error.exit_code is ExitCode.FAILED
    refused = BackupError(
        "No.", "ask again.", code="restore.other-project", exit_code=ExitCode.REFUSED
    )
    assert refused.exit_code is ExitCode.REFUSED


def test_a_failed_check_names_the_check_the_backup_and_the_fix() -> None:
    error = VerifyFailed("members", "state/ledger.db is missing.", "/b/acme.horkos-backup")
    assert isinstance(error, BackupError)
    assert error.what == (
        "The backup /b/acme.horkos-backup failed the check members: state/ledger.db is missing."
    )
    assert error.fix.startswith("use another backup")
    assert (error.check, error.detail, error.code) == (
        "members",
        "state/ledger.db is missing.",
        "backup.verify-failed",
    )
    assert error.exit_code is ExitCode.FAILED


def test_a_failed_restore_says_it_was_rolled_back_and_names_the_pre_restore_backup() -> None:
    kept = RestoreFailed("The disk is full.", "/s/backups/pre-restore-1.horkos-backup")
    assert kept.what == (
        "The disk is full. The restore was rolled back: the state folder is exactly as it was. "
        "The pre-restore backup is kept too: /s/backups/pre-restore-1.horkos-backup."
    )
    assert kept.code == "restore.failed-rolled-back"
    assert kept.fix == "fix the cause above, then run horkos restore again."
    without = RestoreFailed("The disk is full.", "")
    assert without.what.endswith("exactly as it was.")
    assert "pre-restore" not in without.what


def test_every_code_these_errors_carry_is_in_the_catalogue() -> None:
    for code in (VerifyFailed.code, RestoreFailed.code):
        assert code in CATALOGUE


def test_fail_prints_the_error_its_fix_and_code_and_exits_with_its_exit_code() -> None:
    out, err = io.StringIO(), io.StringIO()
    error = BackupError("Not now.", "wait.", code="backup.busy", exit_code=ExitCode.REFUSED)
    with pytest.raises(typer.Exit) as caught:
        fail(Console(Settings(), stdout=out, stderr=err, environ={}), error, {"command": "x"})
    assert caught.value.exit_code == ExitCode.REFUSED
    assert out.getvalue() == ""
    assert err.getvalue().splitlines() == ["error: Not now.", "fix: wait.", "code: backup.busy"]


def test_fail_with_json_prints_one_json_document_naming_the_failed_check() -> None:
    """A script that passes --json gets JSON on a failure too, never the plain text."""
    out, err = io.StringIO(), io.StringIO()
    error = VerifyFailed("members", "the ledger's hash is wrong.", "/b.horkos-backup")
    with pytest.raises(typer.Exit) as caught:
        fail(Console(Settings(json=True), stdout=out, stderr=err, environ={}), error, {"a": 1})
    assert caught.value.exit_code == ExitCode.FAILED
    document = json.loads(out.getvalue())
    assert document["ok"] is False
    assert (document["a"], document["check"], document["code"]) == (1, "members", error.code)
    assert document["error"] == error.what
    assert err.getvalue() == ""
