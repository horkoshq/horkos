"""The config's error codes, `config.*`: data only, one row per ConfigProblem code.

A ConfigProblem keeps its own code, such as `reserved_agent_id`, as P1.1-2 made it; its catalogue
code is `config.` and the same words with hyphens: `config.reserved-agent-id`. Pydantic's own
error types, such as `int_type`, are grouped under a few codes in GROUPS. Each problem's message
already names the key and the line at fault, so each row gives what it means and the usual fix.
"""

from horkos.errors.config_rules import RULE_ROWS
from horkos.errors.entry import ErrorCode, entry

CAUSE = ("The message beside the code names the key or line at fault, and the value found.",)

# fmt: off
# The file, its YAML, its version and the environment's variables.
FILE_ROWS: tuple[tuple[str, str, str, str], ...] = (
    ("invalid-value", "A value isn't valid", "A value breaks a rule of its key.", "correct it."),
    ("wrong-type", "A value has the wrong type", "A key holds another kind of value than it "
     "takes, such as text where a number goes.", "write a value of the kind the message names."),
    ("out-of-range", "A value is out of range", "A number or a length is over or under the "
     "bound its key allows.", "write a value within the bound the message names."),
    ("not-a-choice", "A value isn't one of the choices", "A key takes one of a fixed set of "
     "values, and this isn't one.", "write one of the values the message lists."),
    ("missing", "A required key is missing", "A key the config needs isn't set.", "add it."),
    ("unknown-key", "A key isn't known", "The config has a key Horkos doesn't read, often a typo.",
     "correct the key's name, as the message suggests, or remove it."),
    ("config-not-found", "No horkos.yaml was found", "No config was found in this folder or "
     "above it.", "run the command in your project's folder, or pass --config."),
    ("config-missing", "The config file named isn't there", "--config or HORKOS_CONFIG names a "
     "file that doesn't exist.", "correct the path."),
    ("config-is-folder", "The config path is a folder", "--config names a folder, not a file.",
     "name the horkos.yaml file itself."),
    ("file-unreadable", "The config can't be read", "horkos.yaml can't be opened.",
     "check that you can read it."),
    ("file-too-large", "The config file is too large", "horkos.yaml is over the size Horkos reads.",
     "remove what doesn't belong in it."),
    ("empty-file", "The config file is empty", "horkos.yaml holds nothing.", "write the config."),
    ("not-a-mapping", "The config isn't a mapping", "The file's top level isn't keys and values.",
     "start the file with version: 2 and the sections."),
    ("not-utf8", "A line isn't UTF-8", "A file holds bytes that aren't UTF-8 text.",
     "save it as UTF-8."),
    ("yaml-syntax", "The YAML can't be read", "The file breaks YAML's syntax.",
     "correct the line shown."),
    ("yaml-character", "A character isn't allowed", "The file holds a character YAML forbids.",
     "remove it."),
    ("yaml-version", "A %YAML line is there", "Horkos reads YAML 1.2 only.", "remove the line."),
    ("yaml-documents", "The file holds several documents", "A --- line starts a second "
     "document.", "keep one document."),
    ("yaml-tag", "A YAML tag is used", "Horkos refuses tags such as !!python.", "remove it."),
    ("yaml-complex-key", "A key isn't plain text", "A key is a list or a mapping.",
     "use a plain name."),
    ("yaml-merge-key", "A merge key is used", "Horkos refuses << merge keys.", "write it out."),
    ("yaml-duplicate-key", "A key is set twice", "The same key appears twice in one mapping.",
     "keep one."),
    ("yaml-alias-loop", "An alias refers to itself", "A YAML alias loops.", "remove the alias."),
    ("yaml-unknown-alias", "An alias names no anchor", "A *name has no &name before it.",
     "correct the alias."),
    ("yaml-too-deep", "The file nests too deeply", "Values nest deeper than Horkos reads.",
     "flatten it."),
    ("yaml-too-many-values", "The file holds too many values", "It's over the count Horkos "
     "reads, as an alias bomb would be.", "remove what doesn't belong."),
    ("version-missing", "version is missing", "The file doesn't say its format version.",
     "add version: 2 at the top."),
    ("version-not-whole", "version isn't a whole number", "version must be 1, 2...",
     "write a whole number."),
    ("version-below-1", "version is below 1", "Formats start at version 1.", "write version: 1."),
    ("version-older", "The config is an older format", "This Horkos reads a newer format.",
     "run horkos config migrate."),
    ("version-newer", "The config is a newer format", "A newer Horkos wrote it.",
     "update Horkos."),
    ("version-not-current", "The config's version isn't current", "This Horkos reads another "
     "format version.", "run horkos config migrate, or update Horkos."),
    ("environment-unknown-key", "A variable names no setting", "A HORKOS_<SECTION>__<KEY> "
     "variable doesn't match a key.", "correct its name, as the message suggests."),
    ("environment-group", "A variable names a group", "It names a section, not one setting.",
     "set one key of it."),
    ("environment-list", "A variable names a list", "Lists can't be set from the environment.",
     "edit horkos.yaml instead."),
    ("environment-named", "A variable names a map of your names", "Those can't be set from the "
     "environment.", "edit horkos.yaml instead."),
    ("environment-twice", "Two variables set one key", "Two spellings set the same key.",
     "unset one."),
    ("environment-quote", "A quoted value isn't closed", "The value starts with a quote but "
     "isn't one quoted value.", "close the quote, or remove it."),
)
# fmt: on

GROUPS = {
    "missing": "missing",
    "extra_forbidden": "unknown-key",
    "unknown_key": "unknown-key",
    "literal_error": "not-a-choice",
    "union_tag_invalid": "not-a-choice",
    "enum": "not-a-choice",
    "greater_than": "out-of-range",
    "greater_than_equal": "out-of-range",
    "less_than": "out-of-range",
    "less_than_equal": "out-of-range",
    "string_too_short": "out-of-range",
    "string_too_long": "out-of-range",
    "too_short": "out-of-range",
    "too_long": "out-of-range",
}
"""Pydantic's error types, and the loader's synonyms, by the row that covers them. Any other
`*_type`, such as int_type, is config.wrong-type."""

CONFIG_ENTRIES: dict[str, ErrorCode] = dict(
    entry(f"config.{name}", title, meaning, CAUSE, (fix,))
    for name, title, meaning, fix in (*FILE_ROWS, *RULE_ROWS)
)
"""Every config.* code, by code."""


def config_code(problem_code: str) -> str:
    """The catalogue code of a ConfigProblem's code: config.invalid-value when it has no row."""
    words = GROUPS.get(problem_code) or problem_code.replace("_", "-")
    if problem_code.endswith("_type") and problem_code not in GROUPS:
        words = "wrong-type"
    found = f"config.{words}"
    return found if found in CONFIG_ENTRIES else "config.invalid-value"
