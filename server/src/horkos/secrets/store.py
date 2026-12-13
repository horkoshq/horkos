"""Writing secrets: set_secret and unset_secret, which touch only the keychain.

Environment variables and secret files are the user's to manage; Horkos never writes either.
Before a write, the value is checked: not empty, no leading or trailing whitespace, no line
break and no NUL (each a sign of a bad paste, and a line break would split a header), and under
the backend's size limit. A registry entry's format hint only warns. After the write, the entry
is read back once and compared in constant time, so a keychain that silently mangled it is
caught; neither value is ever shown.

Custom names, for plugins, are listed in an index entry per scope (account `<scope>/.names`, no
name starts with a dot), so `horkos secret list` can show them: keychains can't be searched the
same way on every system. The index holds names only, one per line.
"""

import secrets as random
from collections.abc import Callable
from dataclasses import dataclass

from horkos.secrets.errors import BadSecretValue, KeychainFailed
from horkos.secrets.keychain import Keychain, pick
from horkos.secrets.names import BadSecretName, Scope, SecretName, known
from horkos.secrets.sources import account
from horkos.secrets.value import SecretValue

INDEX = ".names"
CHECK_ACCOUNT = "horkos-check"


@dataclass(frozen=True, slots=True)
class Saved:
    """Where a secret was saved, and any warning about it. Never the value."""

    name: SecretName
    scope: Scope
    keychain: str
    warnings: tuple[str, ...] = ()


def value_problem(value: SecretValue, keychain: Keychain) -> str | None:
    """Why `value` can't be stored, in words that say nothing about it, or None."""
    text = value.reveal()
    if not text:
        return "The value is empty."
    if text != text.strip():
        return "The value starts or ends with whitespace."
    if any(char in text for char in "\r\n\x00\u2028\u2029\x85"):
        return "The value has a line break or a NUL in it."
    if not keychain.fits(text):
        return f"The value is too large for {keychain.described}."
    return None


def set_secret(
    name: str,
    value: SecretValue,
    scope: Scope,
    project: str | None = None,
    *,
    keychain: Callable[[], Keychain] = pick,
) -> Saved:
    """Store `value` as `name` in the keychain at `scope`, check it reads back the same, and
    return where it went. Raises BadSecretValue, NoSecureKeychain or KeychainFailed."""
    checked = SecretName.parse(name)
    chosen = keychain()
    problem = value_problem(value, chosen)
    if problem is not None:
        raise BadSecretValue(problem, ["copy the whole secret again, with nothing around it."])
    where = account(checked, scope, project)
    chosen.write(where, value)
    if chosen.read(where) != value:
        raise KeychainFailed(f"{chosen.described} didn't give back what was saved as {checked}.",
                             ["run horkos secret check, then set it again."])  # fmt: skip
    entry = known(checked)
    warnings: list[str] = []
    if entry is None:
        _index(chosen, scope, project, add=checked)
    elif entry.hint is not None and not entry.hint.matches(value.reveal()):
        warnings.append(f"This doesn't look like {entry.hint.described}. Saved anyway.")
    return Saved(checked, scope, chosen.described, tuple(warnings))


def unset_secret(
    name: str, scope: Scope, project: str | None = None, *, keychain: Callable[[], Keychain] = pick
) -> bool:
    """Remove `name`'s keychain entry at `scope`. False when there was none."""
    checked = SecretName.parse(name)
    chosen = keychain()
    removed = chosen.delete(account(checked, scope, project))
    if known(checked) is None:
        _index(chosen, scope, project, drop=checked)
    return removed


def custom_names(keychain: Keychain, scope: Scope, project: str | None) -> list[SecretName]:
    """The custom names stored at `scope`, from its index."""
    if scope == "project" and not project:
        return []
    found = keychain.read_plain(_index_account(scope, project))
    names: list[SecretName] = []
    for line in (found or "").splitlines():
        try:
            names.append(SecretName.parse(line))
        except BadSecretName:
            continue
    return names


def check(keychain: Keychain) -> None:
    """Write, read back and delete a throwaway entry, under an account no secret uses. Raises
    KeychainFailed when any step fails."""
    where = f"{CHECK_ACCOUNT}/{random.token_hex(4)}"
    probe = SecretValue(random.token_urlsafe(24))
    try:
        keychain.write(where, probe)
        if keychain.read(where) != probe:
            raise KeychainFailed(f"{keychain.described} didn't give back a test entry.")
    finally:
        keychain.delete(where)


def _index_account(scope: Scope, project: str | None) -> str:
    return f"{'user' if scope == 'user' else project}/{INDEX}"


def _index(
    keychain: Keychain,
    scope: Scope,
    project: str | None,
    add: SecretName | None = None,
    drop: SecretName | None = None,
) -> None:
    names = set(custom_names(keychain, scope, project))
    wanted = (names | {add} if add else names) - {drop}
    if wanted == names:
        return
    where = _index_account(scope, project)
    if wanted:
        keychain.write_plain(where, "\n".join(sorted(wanted)))
    else:
        keychain.delete(where)
