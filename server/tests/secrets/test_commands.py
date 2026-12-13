"""horkos secret set, list, unset and check: their words, --json, exit codes, and that no value,
length, prefix or suffix is in stdout, stderr or the logs."""

import json
import logging
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from horkos.cli import app
from horkos.secrets import prompt as prompt_module
from tests.config.loader.files import MINIMAL, write
from tests.secrets.kit import FakeBackend, assert_hidden, plain_secret, token

runner = CliRunner()


@pytest.fixture(autouse=True)
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "acme"
    folder.mkdir()
    write(folder, MINIMAL)
    monkeypatch.chdir(folder)
    monkeypatch.setenv("COLUMNS", "200")
    return folder


@pytest.fixture
def value() -> str:
    return plain_secret()


def run(*args: str, stdin: str | None = None) -> Result:
    return runner.invoke(app, ["secret", *args], input=stdin)


def project_id(fake: FakeBackend) -> str:
    [project] = {each.split("/")[0] for each in fake.accounts() if not each.startswith("user/")}
    return project


def test_set_from_stdin_for_you(
    fake: FakeBackend, value: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        result = run("set", "acme-key", "--custom", "--stdin", stdin=value + "\n")
    assert result.exit_code == 0, result.stderr
    assert result.stdout == "✓ Saved acme-key to a test, for all your projects.\n"
    assert fake.entries["horkos", "user/acme-key"] == value
    assert_hidden(value, result.stdout, result.stderr, caplog.text)


def test_set_for_this_project_with_json(fake: FakeBackend, value: str) -> None:
    result = run("set", "acme-key", "--custom", "--project", "--stdin", "--json", stdin=value)
    document = json.loads(result.stdout)
    assert document == {"command": "horkos secret set", "ok": True, "name": "acme-key",
                        "scope": "project", "keychain": "a test", "notes": []}  # fmt: skip
    assert project_id(fake).startswith("acme-")
    assert_hidden(value, result.stdout, result.stderr)


def test_set_at_the_hidden_prompt(
    fake: FakeBackend, value: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def terminal(stream: object) -> bool:
        return True

    def typed(prompt: str) -> str:
        return value

    monkeypatch.setattr(prompt_module, "is_tty", terminal)
    monkeypatch.setattr(prompt_module.getpass, "getpass", typed)
    result = run("set", "acme-key", "--custom")
    assert result.exit_code == 0, result.stderr
    assert fake.entries["horkos", "user/acme-key"] == value
    assert_hidden(value, result.stdout, result.stderr)


def test_set_without_a_terminal_asks_for_stdin(value: str) -> None:
    result = run("set", "acme-key", "--custom", stdin=value)
    assert result.exit_code == 4
    assert result.stderr.startswith("error: The hidden prompt needs a terminal.\nfix: pipe")
    assert_hidden(value, result.stdout, result.stderr)


def test_set_notes_a_variable_that_wins(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("HORKOS_SECRET_ACME_KEY", plain_secret())
    result = run("set", "acme-key", "--custom", "--stdin", stdin=value)
    assert result.stdout.splitlines()[0] == (
        "! HORKOS_SECRET_ACME_KEY is set here, and wins over the keychain."
    )


def test_set_says_which_configured_backend_it_refused(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyrings.alt.file.PlaintextKeyring")
    result = run("set", "acme-key", "--custom", "--stdin", stdin=value)
    assert result.exit_code == 0
    assert result.stderr == (
        "! Refused keyrings.alt.file.PlaintextKeyring, named in PYTHON_KEYRING_BACKEND: it keeps "
        "secrets in a plaintext file.\n"
    )


@pytest.mark.parametrize(
    ("args", "error"),
    [
        (["acme-key"], "error: acme-key isn't a secret Horkos knows."),
        (["acme-key", "--custom", "--user", "--project"], "error: Pass --project or --user"),
        (["Not A Name", "--custom"], "error: That isn't a secret name"),
    ],
)
def test_usage_errors(args: list[str], error: str) -> None:
    result = run("set", *args, "--stdin", stdin="x")
    assert result.exit_code == 2
    assert result.stderr.startswith(error)


def test_a_token_pasted_as_the_name_is_never_printed() -> None:
    pasted = token("github-classic")
    result = run("set", pasted, "--stdin", "--json", stdin="x")
    assert result.exit_code == 2
    assert_hidden(pasted, result.stdout, result.stderr)


def test_project_scope_needs_a_project(project: Path) -> None:
    (project / "horkos.yaml").unlink()
    result = run("set", "acme-key", "--custom", "--project", "--stdin", stdin="x")
    assert result.exit_code == 3


@pytest.mark.parametrize("stdin", ["", " padded\n"])
def test_a_bad_value_is_refused(stdin: str) -> None:
    result = run("set", "acme-key", "--custom", "--stdin", "--json", stdin=stdin)
    assert result.exit_code == 1
    assert json.loads(result.stdout)["ok"] is False


def test_no_keychain_ends_with_the_safe_options(monkeypatch: pytest.MonkeyPatch) -> None:
    from horkos.secrets import keychain

    monkeypatch.setattr(keychain, "ADMITTED_FOR_TESTS", {})
    result = run("set", "acme-key", "--custom", "--stdin", stdin="x")
    assert result.exit_code == 1
    lines = result.stderr.splitlines()
    assert lines[0] == (
        "error: No secure keychain is available, and Horkos never falls back to a file."
    )
    assert lines[-3].startswith("fix: set HORKOS_SECRET_<NAME>")
    assert lines[-1] == "code: secrets.no-secure-keychain"


def test_list_shows_sources_and_never_values(
    fake: FakeBackend, monkeypatch: pytest.MonkeyPatch, value: str, tmp_path: Path
) -> None:
    run("set", "acme-key", "--custom", "--project", "--stdin", stdin=value)
    run("set", "acme-key", "--custom", "--stdin", stdin=value)
    run("set", "other-key", "--custom", "--stdin", stdin=value)
    monkeypatch.setenv("HORKOS_SECRET_OTHER_KEY", value)
    bad = tmp_path / "loose"
    bad.write_text(value, encoding="utf-8")
    bad.chmod(0o644)
    monkeypatch.setenv("HORKOS_SECRET_LOOSE_KEY_FILE", str(bad))
    result = run("list")
    assert result.exit_code == 0, result.stderr
    lines = result.stdout.splitlines()
    assert lines[0].split() == ["✓", "set", "acme-key", "keychain", "for", "this", "project",
                                "custom"]  # fmt: skip
    assert "keychain for this project wins over the keychain for you." in lines[1]
    # Mode bits mean nothing on Windows, where the file's folder keeps it private.
    count = 3 if sys.platform == "win32" else 2
    assert lines[-1].startswith(f"{count} of 4 secrets set, for project acme-")
    document = json.loads(run("list", "--json").stdout)
    rows = {row["name"]: row for row in document["secrets"]}
    assert rows["other-key"]["source"] == "environment"
    assert rows["other-key"]["shadowed"] == ["keychain-user"]
    assert rows["loose-key"]["state"] == ("set" if sys.platform == "win32" else "refused")
    assert_hidden(value, result.stdout, result.stderr, json.dumps(document))


def test_list_with_no_keychain_still_shows_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from horkos.secrets import keychain

    monkeypatch.setattr(keychain, "ADMITTED_FOR_TESTS", {})
    monkeypatch.setenv("HORKOS_SECRET_ACME_KEY", plain_secret())
    result = run("list")
    assert result.stdout.startswith("No secure keychain is available")
    document = json.loads(run("list", "--json").stdout)
    assert document["keychain"] is None
    sources = {row["name"]: row["source"] for row in document["secrets"]}
    assert sources == {"acme-key": "environment", "backup-passphrase": None}


def test_unset_asks_and_notes_what_it_cant_remove(
    fake: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    run("set", "acme-key", "--custom", "--stdin", stdin="x")
    assert run("unset", "acme-key").exit_code == 4  # No terminal to ask.
    assert run("unset", "acme-key", "--json").exit_code == 2
    monkeypatch.setenv("HORKOS_SECRET_ACME_KEY", "y")
    result = run("unset", "acme-key", "--yes")
    assert result.stdout.splitlines() == [
        "✓ Removed acme-key in a test, for all your projects.",
        "! HORKOS_SECRET_ACME_KEY still sets it: Horkos can't remove that. Unset it where "
        "it's set.",
    ]
    assert fake.entries == {}
    again = json.loads(run("unset", "acme-key", "--yes", "--json").stdout)
    assert again["removed"] is False


def test_check_works_and_fails(fake: FakeBackend) -> None:
    result = run("check")
    assert result.stdout.splitlines()[0] == (
        "✓ a test works: a test entry was saved, read back and removed."
    )
    assert json.loads(run("check", "--json").stdout)["ok"] is True
    fake.mangle = True
    failed = run("check", "--json")
    assert failed.exit_code == 1
    assert fake.entries == {}


@pytest.mark.parametrize("word", ["get", "show", "reveal", "export"])
def test_there_is_no_way_to_read_a_value(word: str) -> None:
    assert run(word, "acme-key").exit_code == 2


def test_the_help_says_a_value_is_never_an_argument() -> None:
    help_text = " ".join(run("set", "--help").stdout.split())
    assert "never given as an argument" in help_text
    assert "no get or show" in " ".join(run("--help").stdout.split())


def test_list_with_no_project_shows_your_own(fake: FakeBackend, project: Path) -> None:
    run("set", "acme-key", "--custom", "--stdin", stdin="x")
    (project / "horkos.yaml").unlink()
    result = run("list")
    assert result.stdout.splitlines()[-1].startswith("1 of 2 secrets set, with no project here.")


def test_list_names_a_refused_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
    result = run("list")
    assert result.stdout.startswith("Refused keyring.backends.null.Keyring, named in")


def test_list_survives_a_failing_keychain(
    fake: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    run("set", "acme-key", "--custom", "--stdin", stdin="x")
    monkeypatch.setenv("HORKOS_SECRET_OTHER_KEY", "y")
    fake.failing = {"get"}
    result = run("list")
    assert result.exit_code == 0
    assert result.stdout.startswith("a test refused to read an entry: RuntimeError.")
    fake.failing = set()
    original = fake.get_password

    def one_fails(service: str, username: str) -> str | None:
        if username == "user/acme-key":
            raise RuntimeError("locked item")
        return original(service, username)

    monkeypatch.setattr(fake, "get_password", one_fails)
    rows = {row["name"]: row for row in json.loads(run("list", "--json").stdout)["secrets"]}
    assert rows["acme-key"]["state"] == "refused"
    assert rows["other-key"]["state"] == "set"


def test_unset_that_fails_says_so(fake: FakeBackend) -> None:
    run("set", "acme-key", "--custom", "--stdin", stdin="x")
    fake.failing = {"delete"}
    result = run("unset", "acme-key", "--yes")
    assert result.exit_code == 1
    assert result.stderr.startswith("error: a test refused to delete an entry: RuntimeError.")
