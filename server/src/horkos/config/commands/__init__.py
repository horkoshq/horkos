"""The `horkos config` commands: schema, validate, explain, models, set, unset and migrate.

The commands live here so the library in horkos.config stays free of Typer: they only call its
public API. cli.py adds config_app to the root app. show_problems() prints a config error's
problems as validate does, for another command that reads a config file, such as a script,
load() loads the config --config names, or prints its problems and exits 3, and change() is the
flow of set and unset (show the diff, check, ask, write) for another command that changes
horkos.yaml, such as horkos backup auto enable.
"""

from horkos.config.commands.change import change
from horkos.config.commands.explain import explain_command
from horkos.config.commands.migrate import migrate_command
from horkos.config.commands.models import models_command
from horkos.config.commands.options import ConfigOption
from horkos.config.commands.schema import schema_command
from horkos.config.commands.set import set_command
from horkos.config.commands.unset import unset_command
from horkos.config.commands.validate import load, show_problems, shown, validate_command
from horkos.output import GET_STARTED, command, new_app

config_app = new_app(
    "config",
    "Check horkos.yaml, explain its keys, show each agent's model and effort, change or remove "
    "a setting, print its JSON Schema, and update its format.",
    no_args_is_help=True,
)

command(
    config_app,
    "validate",
    help="Load horkos.yaml, with the environment's overrides, and list every problem in it. "
    "Exits 3 when it isn't valid.",
    group=GET_STARTED,
    description="Check horkos.yaml and list every problem",
)(validate_command)
command(
    config_app,
    "explain",
    help="Explain a key of horkos.yaml: what it means, its type, default and value, where the "
    "value was set, and the variable that overrides it. Without a key, list every key.",
    group=GET_STARTED,
    description="Explain a key and where its value was set",
    usage="horkos config explain [key]",
)(explain_command)
command(
    config_app,
    "models",
    help="Show the model and effort level each agent runs at, and where each came from: the "
    "default, the agent's role or the agent, and the preset that brought it.",
    group=GET_STARTED,
    description="Show each agent's model and effort, and where they came from",
)(models_command)
command(
    config_app,
    "set",
    help="Change one setting in horkos.yaml, keeping its comments and layout. Shows the change, "
    "checks the whole file as it would be, then asks before writing it.",
    group=GET_STARTED,
    description="Change one setting in horkos.yaml",
)(set_command)
command(
    config_app,
    "unset",
    help="Remove a setting from horkos.yaml, so its default applies, keeping the file's other "
    "comments and layout. Shows the change, checks the file, then asks before writing it.",
    group=GET_STARTED,
    description="Remove a setting from horkos.yaml, so its default applies",
)(unset_command)
command(
    config_app,
    "schema",
    help="Print the JSON Schema that editors check horkos.yaml against, or write it to a file.",
    group=GET_STARTED,
    description="Print the JSON Schema for editors",
)(schema_command)
command(
    config_app,
    "migrate",
    help="Update horkos.yaml to the format this version of Horkos reads. Shows each step and "
    "the change, checks the result, then asks before writing it, with a backup.",
    group=GET_STARTED,
    description="Update horkos.yaml to this version's format",
)(migrate_command)

__all__ = ["ConfigOption", "change", "config_app", "load", "show_problems", "shown"]
