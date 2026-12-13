"""horkos secret list: every secret, set or missing, where it comes from, and what needs it.

Never a value, a length or a hint of one: a secret is set, missing or refused, and its source
is a kind (environment, file, keychain for this project, keychain for you) with the variable's
name. A source that another one wins over is listed as shadowed, so an old exported key doesn't
win unnoticed. Also the project lookup and refusal lines every horkos secret command shares.
"""

from pathlib import Path
from typing import Annotated

import typer

from horkos.config import ConfigLoadError, LoadedConfig, load_config
from horkos.config.commands import show_problems
from horkos.output import Console, Item, JsonValue, ToneName, tone_item
from horkos.secrets.errors import SecretsError
from horkos.secrets.keychain import Keychain, Refusal, pick
from horkos.secrets.names import KNOWN_SECRETS, SCOPES, SecretName, known, name_from_variable
from horkos.secrets.sources import LABELS, Kind, account, from_environment
from horkos.secrets.store import custom_names
from horkos.state import project_id

ProjectOption = Annotated[
    Path | None,
    typer.Option(
        "--config", help="The project's horkos.yaml, which gives its id.", show_default=False
    ),
]
TONES = {"set": ToneName.GO, "missing": ToneName.NEUTRAL, "refused": ToneName.DANGER}


def project_for(out: Console, config: Path | None, *, required: bool) -> str | None:
    """This project's id, from its horkos.yaml. None when there's none and it isn't
    `required`; when it is, the command ends with the config's problems."""
    try:
        loaded = load_config(config)
    except ConfigLoadError as error:
        if required:
            show_problems(out, error)
        return None
    return project_id(loaded, home=Path.home())


def project_config(config: Path | None) -> LoadedConfig | None:
    """This project's config, for where to log a change; None when there's none that loads."""
    try:
        return load_config(config)
    except ConfigLoadError:
        return None


def refusal_lines(refused: tuple[Refusal, ...]) -> list[str]:
    """One line per backend someone configured that Horkos refuses."""
    return [f"Refused {each.backend}, named in {each.where}: {each.reason}." for each in refused]


def list_command(out: Console, config: ProjectOption = None) -> None:
    project = project_for(out, config, required=False)
    keychain: Keychain | None = None
    problem = ""
    try:
        keychain = pick()
    except SecretsError as error:
        problem = error.what
    names = set(KNOWN_SECRETS)
    names |= {name for each in out.environ if (name := name_from_variable(each)) is not None}
    try:
        for scope in SCOPES:
            names |= set(custom_names(keychain, scope, project)) if keychain else set()
    except SecretsError as error:  # Locked or failing: list what the environment holds.
        keychain, problem = None, error.what
    rows = [status_row(out, name, project, keychain) for name in sorted(names)]
    if out.json_mode:
        described = keychain.described if keychain else None
        out.json({"command": "horkos secret list", "ok": True, "project": project,
                  "keychain": described, "keychain_problem": problem or None,
                  "secrets": list[JsonValue](rows)})  # fmt: skip
        return
    if keychain is None:
        out.emit(f"{problem} Run horkos secret check for the fixes.")
    else:
        for line in refusal_lines(keychain.refused):
            out.emit(line)
    out.items([_item(row) for row in rows])
    count = sum(1 for row in rows if row["state"] == "set")
    where = f"for project {project}" if project else "with no project here"
    out.summary(f"{count} of {len(rows)} secrets set, {where}.", "horkos secret set <name>",
                "to set one")  # fmt: skip


def status_row(
    out: Console, name: SecretName, project: str | None, keychain: Keychain | None
) -> dict[str, JsonValue]:
    """What list shows for `name`: its state and every source that has it, in lookup order."""
    kinds: list[Kind] = []
    problem: str | None = None
    try:
        if (found := from_environment(name, out.environ)) is not None:
            kinds.append(found[0].kind)
    except SecretsError as error:  # A refused file: shown, never skipped.
        problem = error.what
    if keychain is not None:
        for scope in SCOPES:
            if scope == "project" and not project:
                continue
            try:
                if keychain.read(account(name, scope, project)) is not None:
                    kinds.append("keychain-project" if scope == "project" else "keychain-user")
            except SecretsError as error:
                problem = error.what
    entry = known(name)
    state = "refused" if problem else "set" if kinds else "missing"
    return {"name": name, "state": state, "source": kinds[0] if kinds else None,
            "shadowed": list[JsonValue](kinds[1:]), "problem": problem,
            "feature": entry.feature if entry else "custom"}  # fmt: skip


def _item(row: dict[str, JsonValue]) -> Item:
    source = row["source"]
    labels: dict[str, str] = {str(kind): label for kind, label in LABELS.items()}
    where = labels.get(str(source), "-")
    shadowed = row["shadowed"]
    details = [str(row["problem"])] if row["problem"] else []
    if isinstance(shadowed, list) and shadowed:
        hidden = ", ".join(labels[str(each)] for each in shadowed)
        details.append(f"{where} wins over the {hidden}.")
    item = tone_item(TONES[str(row["state"])], str(row["state"]), str(row["name"]), where,
                     str(row["feature"]))  # fmt: skip
    return Item(item.tone, item.cells, details=tuple(details))
