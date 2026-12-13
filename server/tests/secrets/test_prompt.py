"""prompt.py: the hidden prompt asked twice, --stdin from a pipe only, and a refusal instead of
ever echoing a value."""

import getpass
import io
import warnings
from collections.abc import Callable

import pytest

from horkos.secrets import BadSecretValue, SecretName, SecretValue
from horkos.secrets import prompt as prompt_module
from horkos.secrets.prompt import Refused, read_value
from tests.secrets.kit import plain_secret

NAME = SecretName("acme-key")


class Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def answers(*values: str) -> Callable[[str], str]:
    queue = list(values)
    asked: list[str] = []

    def ask(prompt: str) -> str:
        asked.append(prompt)
        return queue.pop(0)

    ask.asked = asked  # type: ignore[attr-defined]
    return ask


def test_the_prompt_asks_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    value = plain_secret()
    ask = answers(value, value)
    assert read_value(NAME, False, stdin=Terminal(), ask=ask) == SecretValue(value)
    assert ask.asked == [  # type: ignore[attr-defined]
        "Value for acme-key (hidden): ",
        "Again, to confirm acme-key (hidden): ",
    ]


def test_getpass_is_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(getpass, "getpass", answers("a", "a"))
    assert read_value(NAME, False, stdin=Terminal()) == SecretValue("a")


def test_two_different_values_save_nothing() -> None:
    with pytest.raises(BadSecretValue, match="The two values differ"):
        read_value(NAME, False, stdin=Terminal(), ask=answers("a", "b"))


def test_echo_that_cant_be_hidden_is_refused_before_reading() -> None:
    read: list[bool] = []

    def echoing(prompt: str) -> str:
        warnings.warn("Can not control echo on the terminal.", getpass.GetPassWarning, 2)
        read.append(True)  # getpass would now read with echo on: this must not run.
        return "typed"

    with pytest.raises(Refused, match="can't hide what you type") as caught:
        read_value(NAME, False, stdin=Terminal(), ask=echoing)
    assert read == []
    assert "--stdin" in caught.value.fixes[0]
    assert (caught.value.exit_code, caught.value.code) == (4, "secrets.input-refused")


def test_closed_input_saves_nothing() -> None:
    def closed(prompt: str) -> str:
        raise EOFError

    with pytest.raises(BadSecretValue, match="input closed"):
        read_value(NAME, False, stdin=Terminal(), ask=closed)


def test_no_terminal_means_stdin() -> None:
    with pytest.raises(Refused, match="needs a terminal") as caught:
        read_value(NAME, False, stdin=io.StringIO("x\n"))
    assert "--stdin" in caught.value.fixes[0]


@pytest.mark.parametrize("ending", ["", "\n", "\r\n"])
def test_stdin_reads_one_line(ending: str) -> None:
    value = plain_secret()
    piped = io.StringIO(f"{value}{ending}second line\n" if ending else value)
    assert read_value(NAME, True, stdin=piped) == SecretValue(value)


def test_stdin_refuses_a_terminal() -> None:
    with pytest.raises(Refused, match="which shows what you type"):
        read_value(NAME, True, stdin=Terminal("x\n"))


def test_the_module_never_takes_a_value_as_an_argument() -> None:
    # read_value's only inputs are the name, the --stdin flag and the streams.
    import inspect

    assert list(inspect.signature(prompt_module.read_value).parameters) == [
        "name", "use_stdin", "stdin", "ask"]  # fmt: skip
