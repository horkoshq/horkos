"""horkos secret: set, list, unset and check. Secrets go in, and stay in.

There's deliberately no get or show. A command that prints a value puts it in scrollback,
terminal logs, screen shares and, through an agent that runs it, a transcript. Every output
here, --json included, names secrets and where they come from, and never a value, a length or
any part of one. Read a value with the OS's own tool if you must: docs/reference/secrets.md.
cli.py adds secret_app to the root app; listing.py has horkos secret list.
"""

from horkos.logs import event
from horkos.output import (
    GET_STARTED,
    Console,
    JsonValue,
    ToneName,
    YesOption,
    ask,
    command,
    new_app,
)
from horkos.secrets.command_kit import (
    FOR,
    CustomFlag,
    NameArgument,
    ProjectFlag,
    StdinFlag,
    UserFlag,
    fail,
    keychain_for,
    parse_name,
    say,
    scope_for,
)
from horkos.secrets.errors import SecretsError
from horkos.secrets.listing import ProjectOption, list_command, project_config, project_for
from horkos.secrets.prompt import read_value
from horkos.secrets.sources import from_environment
from horkos.secrets.store import check, set_secret, unset_secret
from horkos.state.logged import existing_state, logged


def set_command(out: Console, name: NameArgument, project: ProjectFlag = False,
                user: UserFlag = False, stdin: StdinFlag = False, custom: CustomFlag = False,
                config: ProjectOption = None) -> None:  # fmt: skip
    entry = parse_name(out, name, custom)
    scope = scope_for(out, entry, project, user)
    project_id = project_for(out, config, required=scope == "project")
    chosen = keychain_for(out)
    loaded = project_config(config)
    with logged(out, existing_state(loaded), loaded):
        try:
            saved = set_secret(entry, read_value(entry, stdin), scope, project_id,
                               keychain=lambda: chosen)  # fmt: skip
        except SecretsError as error:
            fail(out, error)
        event("secret.set", f"Saved the secret {entry} to {chosen.described}, {FOR[scope]}.",
              name=entry, scope=scope, keychain=chosen.name)  # fmt: skip
    shadow = from_environment(entry, out.environ)
    notes = [*saved.warnings]
    if shadow is not None:
        notes.append(f"{shadow[0].detail} is set here, and wins over the keychain.")
    if out.json_mode:
        out.json({"command": "horkos secret set", "ok": True, "name": entry, "scope": scope,
                  "keychain": chosen.described, "notes": list[JsonValue](notes)})  # fmt: skip
        return
    for note in notes:
        say(out, ToneName.ATTENTION, note)
    say(out, ToneName.GO, f"Saved {entry} to {chosen.described}, {FOR[scope]}.")


def unset_command(out: Console, name: NameArgument, project: ProjectFlag = False,
                  user: UserFlag = False, yes: YesOption = False,
                  config: ProjectOption = None) -> None:  # fmt: skip
    entry = parse_name(out, name, custom=True)
    scope = scope_for(out, entry, project, user)
    project_id = project_for(out, config, required=scope == "project")
    chosen = keychain_for(out)
    result: dict[str, JsonValue] = {"command": "horkos secret unset", "name": entry}
    if not yes:
        question = f"Remove {entry} from {chosen.described}, {FOR[scope]}?"
        ask(out, result, question, "Nothing was removed.")
    loaded = project_config(config)
    with logged(out, existing_state(loaded), loaded):
        try:
            removed = unset_secret(entry, scope, project_id, keychain=lambda: chosen)
        except SecretsError as error:
            fail(out, error)
        where = f"in {chosen.described}, {FOR[scope]}"
        facts = {"name": entry, "scope": scope, "keychain": chosen.name}
        if removed:  # One message per outcome: unset_secret's own result is never logged.
            event("secret.unset", f"Removed the secret {entry} {where}.", removed=True, **facts)
        else:
            event("secret.unset", f"Found nothing to remove for the secret {entry} {where}.",
                  removed=False, **facts)  # fmt: skip
    shadow = from_environment(entry, out.environ)
    still = [] if shadow is None else [f"{shadow[0].detail} still sets it: Horkos can't remove "
                                       "that. Unset it where it's set."]  # fmt: skip
    if out.json_mode:
        out.json(result | {"ok": True, "removed": removed, "notes": list[JsonValue](still)})
        return
    done = "Removed" if removed else "There was no entry to remove for"
    say(out, ToneName.GO, f"{done} {entry} in {chosen.described}, {FOR[scope]}.")
    for note in still:
        say(out, ToneName.ATTENTION, note)


def check_command(out: Console) -> None:
    chosen = keychain_for(out)
    try:
        check(chosen)
    except SecretsError as error:
        fail(out, error)
    if out.json_mode:
        out.json({"command": "horkos secret check", "ok": True, "keychain": chosen.described,
                  "backend": chosen.name})  # fmt: skip
        return
    say(out, ToneName.GO, f"{chosen.described} works: a test entry was saved, read back and "
         "removed.")  # fmt: skip
    out.facts([("Backend", chosen.name)])


secret_app = new_app(
    "secret",
    "Store the API keys and tokens Horkos uses, in your OS keychain. There's no get or show: "
    "secrets go into Horkos and stay there.",
    no_args_is_help=True,
)
command(
    secret_app,
    "set",
    help="Save a secret to your OS keychain, for this project or for all of yours. It's typed "
    "at a hidden prompt, twice, or piped in with --stdin: never given as an argument, which "
    "would land in your shell history and the process list.",
    group=GET_STARTED,
    description="Save an API key or token to your keychain",
    usage="horkos secret set <name>",
)(set_command)
command(
    secret_app,
    "list",
    help="List every secret Horkos knows or finds, set or missing, where it comes from and "
    "what needs it. Never a value, nor its length or any part of it.",
    group=GET_STARTED,
    description="Show which secrets are set, and where from",
)(list_command)
command(
    secret_app,
    "unset",
    help="Remove a secret from your keychain, after asking. Variables and files that set it "
    "are yours to remove.",
)(unset_command)
command(
    secret_app,
    "check",
    help="Say which keychain Horkos uses, and prove it works with a throwaway entry, or say "
    "why none is available and what to do.",
    group=GET_STARTED,
    description="Check that a secure keychain works here",
)(check_command)
