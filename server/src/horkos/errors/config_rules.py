"""The config's rule codes, `config.*`: data only, one row per ConfigProblem code of a value's
rules, of a role file's content, and of the engine's models (horkos.errors.config_codes joins
them with the file's own codes).

Each row is the code's words, its title, what it means, and the usual fix.
"""

# fmt: off
RULE_ROWS: tuple[tuple[str, str, str, str], ...] = (
    ("secret-in-config", "A secret is in the config", "A value looks like a token, or a key is "
     "named like a secret.", "remove it, rotate it, and use horkos secret set."),
    ("identifier", "An id isn't valid", "Ids are lowercase letters, digits and single hyphens.",
     "write one such as reviewer-2."),
    ("control-character", "A name holds a control character", "A tab or a line break is in a "
     "name.", "remove it."),
    ("reserved-agent-id", "An agent id is reserved", "The ids operator, all, everyone and room "
     "are the room's own words.", "choose another id."),
    ("duplicate-agent-id", "Two agents share an id", "Each agent needs its own id.",
     "rename one."),
    ("several-coordinators", "More than one coordinator", "Only one agent can coordinate.",
     "keep coordinator: true on one agent."),
    ("handle-is-agent-id", "The operator's handle is an agent id", "The two must differ.",
     "rename one."),
    ("no-agents", "There are no agents", "A room needs at least one agent.", "add one."),
    ("no-repos", "There are no repos", "A room needs at least one repository: the first is "
     "the default.", "add one, with its id and path."),
    ("duplicate-repo-id", "Two repos share an id", "Each repo needs its own id.", "rename one."),
    ("duplicate-repo-path", "Two repos share a path", "Each clone is listed once.",
     "remove one of the two entries."),
    ("duplicate-github", "Two repos share a GitHub name", "Each GitHub repository is listed "
     "once, in any case.", "remove one of the two entries."),
    ("github-slug", "A GitHub name isn't valid", "A repo's github is owner/name, as GitHub "
     "allows them.", "write it as owner/name, such as acme/commerce."),
    ("remote-name", "A remote name isn't valid", "A repo's remote is a name git takes for a "
     "remote.", "write one such as origin or upstream."),
    ("branch-name", "A branch name isn't valid", "A repo's push_branch is a name git takes for "
     "a branch.", "write one such as main, by git check-ref-format's rules."),
    ("role-not-markdown", "A role file isn't Markdown", "An agent's role must name a .md file.",
     "point it at a Markdown file."),
    ("role-file-missing", "A role file is missing", "The role file named isn't there.",
     "create it, or correct the path."),
    ("role-file-not-file", "A role path isn't a file", "An agent's role names a folder or a "
     "device.", "point it at a Markdown file."),
    ("role-file-outside", "A role file is outside the project", "It's outside the config's folder.",
     "copy it inside the folder."),
    ("role-file-unreadable", "A role file can't be read", "Reading it failed.",
     "check that you can read it."),
    ("role-file-not-utf8", "A role file isn't UTF-8", "It holds bytes that aren't UTF-8.",
     "save it as UTF-8."),
    ("role-file-unusable", "A role file can't be used", "It can't be read as a role.",
     "correct it as the message says."),
    ("script-not-yaml", "The fake engine's script isn't YAML", "engine.script must name a .yaml "
     "file.", "point it at a YAML file."),
    ("fake-script-missing", "The fake engine's script is missing", "The file isn't there.",
     "create it, or correct the path."),
    ("fake-script-not-file", "The script path isn't a file", "It names a folder.",
     "point it at a YAML file."),
    ("fake-script-outside", "The script is outside the project", "It's outside the config's "
     "folder.", "copy it inside the folder."),
    ("fake-script-invalid", "The fake engine's script is invalid", "The script breaks its format.",
     "correct the line shown."),
    ("engine-kind-field", "A field doesn't belong to this engine", "The key is for another engine "
     "kind.", "remove it, or change engine.kind."),
    ("loopback-host", "server.host isn't loopback", "The server listens on this machine only.",
     "use 127.0.0.1, ::1 or localhost."),
    ("allowed-host", "An allowed host isn't a host name", "It has a scheme, a path or a wildcard.",
     "write a name such as room.example.org."),
    ("allowed-origin", "An allowed origin isn't an origin", "It needs a scheme and a host only.",
     "write one such as https://room.example.org."),
    ("ipv6-address", "A bracketed address isn't IPv6", "The [ ] hold something else.",
     "write a real IPv6 address."),
    ("trusted-proxy", "A trusted proxy isn't an address", "It isn't an address or a CIDR range.",
     "write one such as 127.0.0.1."),
    ("trusted-proxy-everyone", "A trusted proxy trusts everyone", "A /0 range turns the check "
     "off.", "name your proxy's address."),
    ("tls-needs-both", "TLS needs both files", "Only one of cert and key is set.",
     "set both, or neither."),
    ("duration", "A duration isn't valid", "It isn't a whole number of hours or days from 1h to "
     "30d.", "write one such as 6h, 1d or 7d."),
    ("clock-time", "A time of day isn't valid", "It isn't HH:MM in 24-hour time.",
     'write one such as "03:30", in quotes.'),
    ("at-needs-days", "A time of day needs every in days", "backups.automatic.at is a time of "
     "day, so every must be whole days.", "write every as 1d or 7d, or remove at."),
    ("keys-need-recipients", "Automatic backups need a key to encrypt to", "backups.automatic."
     "encrypt is keys, and backups.encrypt_to is empty.", "add a public key to encrypt_to, or "
     "pick passphrase or none."),
    ("log-area", "A logging area isn't known", "logging.levels names an area that isn't "
     "horkos.<area> or aiohttp.", "name an area such as horkos.engines."),
    ("log-total-below-file", "The logs folder cap is below one file", "logging.max_total_mb is "
     "smaller than logging.max_file_mb.", "make max_total_mb at least max_file_mb."),
    ("path-backslash", "A path uses backslashes", "Paths are written with /.", "use /."),
    ("path-not-relative", "A path must be relative", "It must be inside the config's folder.",
     "write a relative path."),
    ("path-parent", "A path leaves the folder", "It uses .. to leave the config's folder.",
     "keep it inside."),
    ("model-name", "A model name isn't valid", "It holds spaces.", "write the model's id."),
    ("effort-word", "An effort level isn't known", "It isn't one of the effort words.",
     "write one the message lists."),
    ("default-without-model", "A default has no model", "models.default needs a model.",
     "add one."),
    ("unknown-model", "A model isn't known", "The engine doesn't list that model.",
     "pick one horkos config models shows."),
    ("unknown-preset", "A preset isn't defined", "No built-in or models.presets entry has that "
     "name.", "define it, or correct the name."),
    ("unknown-role", "A role isn't known", "No agent uses that role.", "correct its name."),
    ("role-name-twice", "A role is chosen twice", "Two choices name one role.", "keep one."),
    ("preset-without-effort", "A preset has no effort", "The model takes an effort level.",
     "add one."),
    ("effort-not-accepted", "The model takes no effort level", "The model has no effort levels.",
     "remove the effort."),
    ("effort-without-levels", "The engine has no effort levels", "This engine takes no effort.",
     "remove it."),
    ("extra-model-known", "A model is already known", "models.extra repeats a known model.",
     "remove the entry."),
    ("edit-failed", "An edit can't be made", "A change to horkos.yaml can't apply to the file.",
     "edit the file by hand."),
    ("unknown-variable", "A role names an unknown variable", "A {{ name }} in a role file isn't "
     "one Horkos fills in.", "use a variable the message lists."),
    ("no-front-matter", "A role has no front matter", "A role starts with --- and its fields.",
     "add them."),
    ("front-matter-open", "The front matter isn't closed", "No closing --- line.", "add it."),
    ("front-matter-shape", "The front matter isn't a mapping", "It isn't keys and values.",
     "correct it."),
    ("missing-key", "A front matter key is missing", "A required field isn't set.", "add it."),
    ("not-bool", "A field isn't true or false", "It takes true or false.", "write one."),
    ("not-text", "A field isn't text", "It takes text.", "write text."),
    ("summary-too-long", "A role's summary is too long", "It's over the limit.", "shorten it."),
    ("summary-not-a-sentence", "A role's summary isn't a sentence", "It needs a capital and a "
     "full stop.", "write one sentence."),
    ("missing-section", "A role lacks a section", "A required heading is missing.", "add it."),
    ("section-order", "A role's sections are out of order", "Sections follow a set order.",
     "reorder them."),
    ("role-length", "A role is too short or long", "Its length is outside the bounds.",
     "say more, or cut."),
    ("mission-length", "A role's mission is too long", "It's over the limit.", "shorten it."),
    ("no-checklist", "A role has no checklist", "Its checklist section is empty.", "add items."),
    ("no-numbered-steps", "A role has no numbered steps", "Its steps aren't numbered.",
     "number them."),
    ("no-team", "A role doesn't name its team", "It doesn't say whom it works with.", "add it."),
    ("em-dash", "A role uses an em dash", "Roles use no em dashes.", "use a colon or a comma."),
    ("filler", "A role holds filler words", "A word that says nothing.", "write the real text."),
    ("placeholder", "A role holds a placeholder", "Text such as TODO is left in.",
     "write the real text."),
    ("tool-name", "A role names a tool", "Roles stay tool-neutral.", "name the job instead."),
)
# fmt: on
