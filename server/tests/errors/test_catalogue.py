"""The catalogue's conventions: every code well formed, used, and on every error a user can see."""

import ast
import importlib
import inspect
import pkgutil
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

import horkos
from horkos.engines.errors import ERROR_KINDS
from horkos.errors import CATALOGUE, REPORT, UNEXPECTED, ErrorCode, code_of, lookup
from horkos.errors.catalogue import ENTRIES
from horkos.errors.config_codes import CONFIG_ENTRIES, GROUPS

SOURCE = Path(horkos.__file__).parent
INTERNAL = {
    "horkos.checks.spdx.SpdxError": "caught by the license checks, shown as check.bad-config",
    "horkos.engines.fake.parse.ScriptError": "caught by the config loader, a config problem",
    "horkos.engines.fake.parse._KeyedError": "caught in the parser, a ScriptError",
    "horkos.state.paths.BadName": "caught by the ledger backup, a LedgerError with its code",
    "horkos.checks.line_cap_hook.SkipError": "the hook's own control flow: it skips the file",
    "horkos.config.loader.yaml_data._StopError": "the YAML reader's own control flow",
    "horkos.engines.contract.handler.HandlerError": "the engine contract tests' own failure",
    "horkos.backups.manifest.ManifestError": "caught by verify, a VerifyFailed naming its check",
    "horkos.git_tool.GitToolError": "caught by the sample builder and the repos runner, each "
    "raising its own coded error: a SampleError or a GitReadError",
    "horkos.text_rules.TextError": "caught by the rooms' and threads' decide and the config, a "
    "rooms.bad-title, rooms.bad-reason, threads.bad-*, messages.bad-text or config problem",
}
"""Exceptions that never reach a user, so carry no code, with what becomes of them."""
CODED_WHERE_RAISED = ("LedgerError", "SecretsError", "CheckError")
"""Classes whose code is given at each raise: every call must pass `code=`."""


def every_exception() -> Iterator[type[BaseException]]:
    for module in pkgutil.walk_packages(horkos.__path__, "horkos."):
        if not module.name.endswith("__main__"):
            importlib.import_module(module.name)
    pending, seen = [BaseException], set[type[BaseException]]()
    while pending:
        for each in pending.pop().__subclasses__():
            if each not in seen:
                seen.add(each)
                pending.append(each)
                if each.__module__.startswith("horkos."):
                    yield each


def literals() -> set[str]:
    found: set[str] = set()
    for path in SOURCE.rglob("*.py"):
        if "errors" in path.relative_to(SOURCE).parts[:1]:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                found.add(node.value)
    return found


NAME_FIRST = re.compile(r"(-|git |horkos |version |[a-z_]+\.[a-z_])")
"""A sentence may start with a key, a flag or a command, written as typed: server.host, --user."""
VAGUE = re.compile(r"(something went wrong|an error occurred|(it|the operation) failed)\.", re.I)


def sentence(text: str) -> bool:
    return text[0].isupper() or NAME_FIRST.match(text) is not None


@pytest.mark.parametrize("entry", CATALOGUE.values(), ids=lambda entry: entry.code)
def test_each_entry_reads_well(entry: ErrorCode) -> None:
    assert sentence(entry.title)
    assert not entry.title.endswith(".")
    assert sentence(entry.meaning)
    assert entry.meaning.endswith(".")
    assert VAGUE.fullmatch(entry.meaning) is None
    assert all(sentence(each) and each.endswith(".") for each in entry.causes)
    assert all(not each[0].isupper() and each.endswith(".") for each in entry.fixes)  # After fix:
    if entry.owner == "bug":
        assert REPORT in " ".join(entry.fixes), "a bug says how to report it"


def test_codes_are_unique_across_both_tables() -> None:
    files = (
        "catalogue.py",
        "access_codes.py",
        "backup_codes.py",
        "repo_codes.py",
        "room_codes.py",
        "thread_codes.py",
        "file_codes.py",
    )
    source = "".join((SOURCE / "errors" / each).read_text(encoding="utf-8") for each in files)
    written = re.findall(r'entry\("([a-z0-9.-]+)"', source)
    assert len(written) == len(set(written)) == len(ENTRIES)  # dict() would drop a repeat.
    assert not set(ENTRIES) & set(CONFIG_ENTRIES)
    assert len(CATALOGUE) == len(ENTRIES) + len(CONFIG_ENTRIES)


def test_every_code_is_used_or_reserved() -> None:
    found = literals()
    grouped = {f"config.{each}" for each in GROUPS.values()}
    grouped |= {"config.wrong-type", "config.invalid-value"}

    grouped |= {"engine." + kind.replace("_", "-") for kind in ERROR_KINDS}  # EngineError.code

    def used(code: str) -> bool:
        if code in found or code in grouped or CATALOGUE[code].reserved_for:
            return True
        words = code.removeprefix("config.")  # A ConfigProblem's code, as the loader writes it.
        return code.startswith("config.") and {words, words.replace("-", "_")} & found != set()

    unused = [code for code in CATALOGUE if code != UNEXPECTED and not used(code)]
    assert not unused, f"raise these, or give them reserved_for: {unused}"


def sets_code(kind: type[BaseException]) -> bool:
    """Whether its __init__ sets self.code, as StartFailed copies its error's."""
    init = kind.__dict__.get("__init__")
    return init is not None and "self.code = " in inspect.getsource(init)


def test_every_error_a_user_can_see_carries_a_code() -> None:
    missing: list[str] = []
    for kind in every_exception():
        name = f"{kind.__module__}.{kind.__qualname__}"
        if name in INTERNAL:
            continue
        code = inspect.getattr_static(kind, "code", None)
        given = inspect.signature(kind.__init__).parameters.get("code")
        if isinstance(code, str):
            assert code in CATALOGUE, f"{name}.code {code} isn't in the catalogue"
        elif not isinstance(code, property) and given is None and not sets_code(kind):
            missing.append(name)
    assert not missing, f"give these a code, or list them in INTERNAL with why: {missing}"


def test_classes_coded_where_raised_always_get_a_code() -> None:
    calls: list[str] = []
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in CODED_WHERE_RAISED
                and not any(keyword.arg == "code" for keyword in node.keywords)
            ):
                calls.append(f"{path.relative_to(SOURCE)}:{node.lineno}")
    assert not calls, f"pass code= from horkos.errors: {calls}"


def test_code_of_and_lookup() -> None:
    class CodedError(Exception):
        code = "state.locked"

    class UnknownError(Exception):
        code = "state.nothing-like-it"

    assert code_of(CodedError()) == "state.locked"
    assert code_of(UnknownError()) == UNEXPECTED
    assert code_of(ValueError()) == UNEXPECTED
    assert lookup("nope.nope") is CATALOGUE[UNEXPECTED]
    assert lookup("state.locked").docs.endswith("/reference/errors/#state-locked")
