"""The secret filter: no revealed value and no known token format reaches any log, on any path."""

import json
import logging
from collections import deque
from pathlib import Path

import pytest

from horkos.logs import event, log_context, log_error
from horkos.logs.redact import MASK, known_secrets, scrub, scrub_all
from horkos.secrets import SecretValue
from horkos.secrets import value as value_module
from tests.log_kit import Logs

REVEALED = "hunter2-correct-horse"  # A test value, revealed on purpose: the filter must catch it.
TOKEN = "ghp_" + "A" * 36


@pytest.fixture(autouse=True)
def revealed(monkeypatch: pytest.MonkeyPatch) -> None:
    """A fresh list of revealed values, with REVEALED revealed, as a call to an API would."""
    monkeypatch.setattr(value_module, "_revealed", deque[SecretValue](maxlen=64))
    SecretValue(REVEALED).reveal()
    SecretValue("short").reveal()  # Too short to replace safely.


def test_known_secrets_are_long_enough_and_longest_first() -> None:
    SecretValue(REVEALED + "-and-more").reveal()
    assert known_secrets() == [REVEALED + "-and-more", REVEALED]


def test_scrub_masks_values_and_token_formats() -> None:
    assert scrub(f"key={REVEALED} t={TOKEN} short", known_secrets()) == f"key={MASK} t={MASK} short"
    nested = {"a": [f"x{REVEALED}", 3, {"b": TOKEN}], "n": None}
    assert scrub_all(nested, known_secrets()) == {"a": [f"x{MASK}", 3, {"b": MASK}], "n": None}


def test_every_path_into_a_record_is_scrubbed(logs: Logs, tmp_path: Path) -> None:
    with log_context(session=REVEALED):
        event("secret.set", f"Saved {REVEALED}.", name=TOKEN, notes=[REVEALED])
        try:
            try:
                raise ValueError(f"the API refused {REVEALED}")
            except ValueError as cause:
                raise RuntimeError(f"call failed with {TOKEN}") from cause
        except RuntimeError as error:
            log_error(error, event="request.failed", action="answered 500", affected=REVEALED)
        logging.getLogger("aiohttp.server").warning("library saw %s", REVEALED)
    console = logs.text
    files = "".join(path.read_text(encoding="utf-8") for path in (logs.folder).iterdir())
    for written in (console, files):
        assert REVEALED not in written
        assert TOKEN not in written
        assert MASK in written
    failed = next(json.loads(line) for line in files.splitlines() if "request.failed" in line)
    assert failed["error"]["cause_chain"][1]["message"] == f"the API refused {MASK}"
    assert MASK in failed["error"]["traceback"]
    assert failed["context"] == {"session": MASK}
