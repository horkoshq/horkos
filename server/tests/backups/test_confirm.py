"""confirm.py: horkos restore's preview, in words and as --json's fields, and the question after
it. Losing events means typing the project's name; otherwise it's yes or no; --yes answers for a
script; with --json or without a terminal, no one is asked and nothing changes."""

import io
import json
import sys
from pathlib import Path

import pytest
import typer

from horkos.backups.confirm import Asker, show
from horkos.backups.prepare import Prepared, prepare
from horkos.output import Console, JsonValue, Settings
from tests.backups.kit import Built, backup, build


class Stream(io.StringIO):
    def isatty(self) -> bool:
        return False


class Keyboard(io.StringIO):
    """Standard input that is a terminal, with what the person types."""

    def isatty(self) -> bool:
        return True


def always(_: object) -> bool:
    return True


def console(json_mode: bool = False) -> tuple[Console, Stream, Stream]:
    out, err = Stream(), Stream()
    wide = {"COLUMNS": "400"}
    return Console(Settings(json=json_mode), stdout=out, stderr=err, environ=wide), out, err


@pytest.fixture
def built(tmp_path: Path) -> Built:
    return build(tmp_path, events=5)


@pytest.fixture
def losing(built: Built) -> Prepared:
    """A restore that loses the 3 events made since its backup: the dangerous case."""
    made = backup(built).path
    built.add(3)
    return prepare(built.request(made))


@pytest.fixture
def same(built: Built) -> Prepared:
    return prepare(built.request(backup(built).path))


def typed(monkeypatch: pytest.MonkeyPatch, answer: str) -> None:
    """A terminal on standard input, where `answer` is typed."""
    monkeypatch.setattr(sys.modules["horkos.output.confirm"], "is_tty", always)
    monkeypatch.setattr(sys, "stdin", Keyboard(answer))


def test_the_preview_in_words(built: Built, losing: Prepared) -> None:
    out, stdout, _ = console()
    preview = show(out, losing)
    name, made = losing.request.backup.name, losing.verified.manifest.created
    text = stdout.getvalue()
    assert f"{name}, made {made:%Y-%m-%d %H:%M} UTC" in text
    assert "5 events, the last at " in text
    assert "8 events, the last at " in text
    assert (
        "This backup is less than a minute older than your ledger: 3 events made since it" in text
    )
    assert f"ledger.db, project.json and files/ in {built.state}" in text
    assert f"a pre-restore backup, in {built.state / 'backups'}" in text
    assert "another project" not in text
    assert preview == {
        "command": "horkos restore", "backup": str(losing.request.backup), "events": 5,
        "current_events": 8, "dangerous": True, "files_held": 0, "files_filled": 0,
        "files_missing": 0,
        "difference": "This backup is less than a minute older than your ledger: 3 events made "
                      "since it will be replaced.",
    }  # fmt: skip


def test_the_preview_of_a_folder_without_a_ledger(built: Built) -> None:
    made = backup(built).path
    built.ledger.unlink()
    out, stdout, _ = console()
    preview = show(out, prepare(built.request(made)))
    assert "no ledger" in stdout.getvalue()
    assert "nothing to back up: there's no ledger" in stdout.getvalue()
    assert preview["current_events"] is None
    assert preview["dangerous"] is False


def test_the_preview_warns_of_another_projects_backup(tmp_path: Path, built: Built) -> None:
    other = build(tmp_path / "other", events=2, name="other-9f9f9f")
    out, stdout, _ = console()
    show(out, prepare(built.request(backup(other).path, other=True)))
    assert (
        "Warning: this backup is of another project, other-9f9f9f. --other-project restores it "
        "here." in stdout.getvalue()
    )


def test_with_json_the_preview_prints_nothing(losing: Prepared) -> None:
    out, stdout, _ = console(json_mode=True)
    assert show(out, losing)["dangerous"] is True
    assert stdout.getvalue() == ""


def test_yes_answers_without_asking(losing: Prepared, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdin", Keyboard("never read"))
    out, _, _ = console()
    preview: dict[str, JsonValue] = {}
    Asker(out, True, "Acme", preview)(losing)
    assert preview["dangerous"] is True
    assert sys.stdin.read() == "never read"


def test_losing_events_asks_for_the_projects_name(
    losing: Prepared, monkeypatch: pytest.MonkeyPatch
) -> None:
    typed(monkeypatch, "Acme\n")
    out, stdout, _ = console()
    Asker(out, False, "Acme", {})(losing)
    assert stdout.getvalue().endswith(
        "Acme\nType Acme to replace this ledger with the backup, or press Enter to cancel: "
    )


@pytest.mark.parametrize("answer", ["\n", "y\n", "acme\n", "Acm\n"])
def test_anything_but_the_name_changes_nothing(
    losing: Prepared, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    typed(monkeypatch, answer)
    out, stdout, _ = console()
    with pytest.raises(typer.Exit) as caught:
        Asker(out, False, "Acme", {})(losing)
    assert caught.value.exit_code == 1
    assert stdout.getvalue().rstrip().endswith("Nothing was changed.")


@pytest.mark.parametrize(("answer", "goes"), [("y\n", True), ("yes\n", True), ("\n", False)])
def test_losing_nothing_is_a_yes_or_no(
    same: Prepared, monkeypatch: pytest.MonkeyPatch, answer: str, goes: bool
) -> None:
    typed(monkeypatch, answer)
    out, stdout, _ = console()
    asker = Asker(out, False, "Acme", {})
    if goes:
        asker(same)
    else:
        with pytest.raises(typer.Exit):
            asker(same)
    assert "Restore this backup? [y/N] " in stdout.getvalue()
    assert "Type Acme" not in stdout.getvalue()


def test_without_a_terminal_the_question_is_refused(same: Prepared) -> None:
    out, _, stderr = console()
    with pytest.raises(typer.Exit) as caught:
        Asker(out, False, "Acme", {})(same)
    assert caught.value.exit_code == 4
    assert "pass --yes" in stderr.getvalue()


def test_with_json_even_losing_events_needs_yes(losing: Prepared) -> None:
    out, stdout, _ = console(json_mode=True)
    with pytest.raises(typer.Exit) as caught:
        Asker(out, False, "Acme", {})(losing)
    assert caught.value.exit_code == 2
    document = json.loads(stdout.getvalue())
    assert document["ok"] is False
    assert document["applied"] is False
    assert (document["code"], document["dangerous"]) == ("input.needs-terminal", True)
    assert document["fix"] == ["pass --yes to apply the changes."]
