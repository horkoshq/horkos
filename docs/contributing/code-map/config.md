---
title: "Code map: config"
description: "horkos.config: horkos.yaml: the models it's checked against, and the loader that reads it. Its modules in reading order, what each offers and uses."
---

<!-- Written by scripts/code_map.py from the code. Don't edit it: run just code-map. -->

# config

horkos.yaml: the models it's checked against, and the loader that reads it.

**Depends on:** backup_names, engines, errors, logs, output, rooms, secrets, state, text_rules.

**Used by:** access, backups, cli, engines, files, ledger, logs, repos, rooms, secrets, server, state, templates, threads.

**Tests:** [`server/tests/config/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/__init__.py) | horkos.yaml: the models it's checked against, and the loader that reads it. | `CANT_EXPRESS`, `CAPABILITIES`, `CONFIG_NAME`, `CONFIG_VARIABLE`, `CURRENT_VERSION`, `LOOPBACK_HOSTS`, `MAX_ROLE_FILE_BYTES`, `MIGRATIONS` and 110 more | none |
| [`config/base.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/base.py) | ConfigModel, the base of every model in horkos.yaml. | `ConfigModel` | none |
| [`config/refnames.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/refnames.py) | The rules git and GitHub set for the names horkos.yaml's repos hold: branch names, remote names and GitHub's owner/name. | `ref_problem`, `branch_problem`, `remote_problem`, `github_problem` | none |
| [`config/root.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/root.py) | HorkosConfig: every section of horkos.yaml, and the rules that span sections. | `HorkosConfig` | none |
| [`config/types.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/types.py) | Field types that more than one section of horkos.yaml uses. | nothing | none |

## config/commands

The `horkos config` commands: schema, validate, explain, models, set, unset and migrate.

**Depends on:** logs, output, state.

**Used by:** backups, cli, engines, repos, secrets, server, state, templates.

**Tests:** [`server/tests/config/commands/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/commands/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/commands/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/__init__.py) | The `horkos config` commands: schema, validate, explain, models, set, unset and migrate. | `ConfigOption`, `change`, `config_app`, `load`, `show_problems`, `shown` | output |
| [`config/commands/change.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/change.py) | The flow horkos config set and unset share: name the setting, plan the change, show it, ask, then apply it through the config writer. | `setting`, `edit_or_fail`, `change` | logs, output, state |
| [`config/commands/explain.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/explain.py) | horkos config explain: what a key of horkos.yaml means, its value, and where it was set. | `explain_command` | output |
| [`config/commands/key_names.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/key_names.py) | A key named on the command line: what the models say about it, or a usage error that names the closest key horkos.yaml can hold. | `facts_for`, `fail_unknown_key` | output |
| [`config/commands/migrate.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/migrate.py) | horkos config migrate: update horkos.yaml to the format this Horkos reads. | `migrate_command` | output |
| [`config/commands/models.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/models.py) | horkos config models: the model and effort each agent runs at, and where each came from. | `models_command` | output |
| [`config/commands/options.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/options.py) | The --config option, which every `horkos config` command takes. | nothing | none |
| [`config/commands/schema.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/schema.py) | horkos config schema: print the JSON Schema of horkos.yaml, or write it, or the reference. | `write_text`, `schema_command` | output |
| [`config/commands/set.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/set.py) | horkos config set: change one setting in horkos.yaml, keeping its comments and layout. | `set_command` | output |
| [`config/commands/unset.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/unset.py) | horkos config unset: remove a setting from horkos.yaml, so its default applies, keeping the file's other comments and layout. | `unset_command` | output |
| [`config/commands/validate.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/validate.py) | horkos config validate: load horkos.yaml, and say that it's valid or list every problem. | `shown`, `load`, `source_data`, `problem_data`, `problem_item`, `show_problems`, `validate_command` | output |
| [`config/commands/values.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/values.py) | The values a loaded config holds, one row per key path, with where each was set. | `value_rows`, `rows_data`, `row_lines` | output |
| [`config/commands/writing.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/commands/writing.py) | What the commands that write horkos.yaml share: the problems that stop a change. | `list_problems` | output |

## config/document

The document layer: horkos.yaml edited in place, keeping its comments, order and layout.

**Depends on:** backup_names.

**Used by:** none.

**Tests:** [`server/tests/config/document/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/document/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/document/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/__init__.py) | The document layer: horkos.yaml edited in place, keeping its comments, order and layout. | `ConfigDocument`, `EditError`, `Layout`, `WriteError`, `backup_path`, `delete_key`, `get_value`, `move_key` and 4 more | backup_names |
| [`config/document/columns.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/columns.py) | Comment columns: moving every comment of a value when its key goes to another depth, and putting one comment at a column. | `move_comments`, `set_column` | none |
| [`config/document/diff.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/diff.py) | preview(): the change between two texts of horkos.yaml, as a unified diff to show first. | `preview` | none |
| [`config/document/document.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/document.py) | ConfigDocument: horkos.yaml loaded for editing, and its text when dumped. | `ConfigDocument` | none |
| [`config/document/edits.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/edits.py) | The edits a ConfigDocument takes, each by KeyPath, each keeping comments where they belong. | `get_value`, `set_value`, `rename_key`, `move_key`, `delete_key` | none |
| [`config/document/gaps.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/gaps.py) | The text between two items of a mapping or list: line ends, blank lines and comments. | `split_lead`, `shift`, `is_mapping`, `is_list`, `is_block`, `key_at`, `new_token`, `Gap` and 3 more | none |
| [`config/document/layout.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/layout.py) | How horkos.yaml is laid out, beyond what ruamel.yaml's round trip keeps: its line endings, byte order mark, final line break, document markers and indents. | `Layout`, `as_lf`, `read_layout` | none |
| [`config/document/places.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/places.py) | Finding a key path in a ConfigDocument, for the edits: where its value sits, and the column its keys are written at. | `EditError`, `Place`, `find`, `holds`, `key_place`, `keys_column`, `child_column`, `file_name` | none |
| [`config/document/placing.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/placing.py) | Putting a value in a mapping or list: a new key, or a new value for one, with the comment lines around it left where they belong. | `insert`, `append`, `replace`, `editable` | none |
| [`config/document/write.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/document/write.py) | replace_file(): write new text over horkos.yaml or a role file in one step. | `WriteError`, `replace_file` | backup_names |

## config/loader

The config loader: turns horkos.yaml on disk into a checked HorkosConfig.

**Depends on:** engines, errors, secrets.

**Used by:** none.

**Tests:** [`server/tests/config/loader/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/loader/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/loader/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/__init__.py) | The config loader: turns horkos.yaml on disk into a checked HorkosConfig. | `CONFIG_NAME`, `CONFIG_VARIABLE`, `FILE_ONLY`, `VERSION_KEY`, `ConfigLoadError`, `ConfigProblem`, `FileProblem`, `KeyPath` and 12 more | none |
| [`config/loader/core_schema.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/core_schema.py) | How an unquoted YAML value becomes null, a bool, a number or text: YAML 1.2's core schema. | `resolve_plain` | none |
| [`config/loader/environment.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/environment.py) | Turns HORKOS_&lt;SECTION>__&lt;KEY> environment variables into overrides of horkos.yaml. | `Override`, `variable_for`, `looks_secret`, `is_override`, `read_environment` | none |
| [`config/loader/errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/errors.py) | ConfigProblem, one thing wrong with the config, and ConfigLoadError, which holds them all. | `join_words`, `ConfigProblem`, `ConfigLoadError` | errors |
| [`config/loader/fake_script.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/fake_script.py) | Reads the fake engine's script, when engine.script names one. | `read_fake_script`, `fake_script_problems` | engines |
| [`config/loader/find.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/find.py) | Finds horkos.yaml: the path given, then HORKOS_CONFIG, then the current folder and up. | `find_config` | none |
| [`config/loader/keys.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/keys.py) | The keys horkos.yaml can hold, read from the models, so nothing here repeats them. | `ListOf`, `MapOf`, `config_keys`, `required_sections`, `lookup`, `single_values`, `keys_of` | none |
| [`config/loader/layers.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/layers.py) | Merges the layers of the config, in order, and records where each value came from. | `Layered`, `layer`, `sources_of` | none |
| [`config/loader/load.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/load.py) | load_config(), the one way to load horkos.yaml: find it, read it, layer it, check it. | `LoadedConfig`, `load_config` | engines |
| [`config/loader/read_yaml.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/read_yaml.py) | Reads one YAML file into plain data, with a position for every key and value. | `YamlDocument`, `YamlValue`, `read_yaml_value`, `read_yaml`, `read_value` | none |
| [`config/loader/resolve.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/resolve.py) | Turns the paths stored in horkos.yaml into paths on this machine, for the code that uses them. | `resolve_relative_file`, `resolve_local_path` | none |
| [`config/loader/role_files.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/role_files.py) | Checks that each agent's role file is a file inside the folder that holds horkos.yaml. | `role_file_problems`, `file_problem` | none |
| [`config/loader/secret_guard.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/secret_guard.py) | Places the secrets guard's findings in horkos.yaml: a config problem at each secret's line. | `secret_problems` | secrets |
| [`config/loader/sources.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/sources.py) | Where a value in the config came from: KeyPath names it, Source says where it was set. | `KeyPath`, `Source`, `Origin` | none |
| [`config/loader/validation.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/validation.py) | Turns Pydantic's validation errors into problems placed at the key or value at fault. | `validation_problems` | none |
| [`config/loader/yaml_data.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/yaml_data.py) | Turns the YAML parser's events into plain data, with an origin for every key path. | `parse_events`, `Built`, `build` | none |
| [`config/loader/yaml_errors.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/loader/yaml_errors.py) | Words the YAML parser's errors for people: what's wrong on the line, and what to do. | `syntax_problem`, `character_problem` | none |

## config/migrations

Versions of horkos.yaml's format, and the migrations that take a file from one to the next.

**Depends on:** none.

**Used by:** none.

**Tests:** [`server/tests/config/migrations/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/migrations/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/migrations/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/migrations/__init__.py) | Versions of horkos.yaml's format, and the migrations that take a file from one to the next. | `CURRENT_VERSION`, `MIGRATIONS`, `FileVersion`, `Migration`, `check_registry`, `migrate`, `plan`, `read_version` | none |
| [`config/migrations/registry.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/migrations/registry.py) | Migration, one step of horkos.yaml's format, and the checks every registry of them passes. | `Migration`, `check_registry` | none |
| [`config/migrations/v1_to_v2.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/migrations/v1_to_v2.py) | Version 1 to 2: paths.checkout becomes the first entry of repos. | `id_for` | none |
| [`config/migrations/version.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/migrations/version.py) | Reads the version of horkos.yaml's format and checks it, before anything else is checked. | `FileVersion`, `version_problems`, `read_version` | none |

## config/model_choice

Which model and effort level each agent runs at: the capability table, the rules that need it, and resolve(), which says where each part came from.

**Depends on:** none.

**Used by:** none.

**Tests:** [`server/tests/config/model_choice/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/model_choice/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/model_choice/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/__init__.py) | Which model and effort level each agent runs at: the capability table, the rules that need it, and resolve(), which says where each part came from. | `CAPABILITIES`, `Capabilities`, `EngineFacts`, `Layer`, `ModelFacts`, `PresetFacts`, `Resolved`, `SetBy` and 8 more | none |
| [`config/model_choice/capabilities.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/capabilities.py) | The capability table: the models each engine accepts, their effort levels, and the built-in presets fast, balanced and deep. | nothing | none |
| [`config/model_choice/table.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/table.py) | The capability table's types, the checks it passes at import, and the lookups the rest of model_choice uses, so capabilities.py stays a plain list of facts. | `ExtraModelLike`, `ModelFacts`, `PresetFacts`, `EngineFacts`, `Capabilities`, `engine_facts`, `has_efforts`, `find_model` and 4 more | none |
| [`config/model_choice/check.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/check.py) | check_choices(): the rules on models and efforts that need the engine and the capability table. | `check_choices` | none |
| [`config/model_choice/in_use.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/in_use.py) | The capability table in use: CAPABILITIES, unless a test swaps in its own with using_table(). | `table_in_use`, `using_table` | none |
| [`config/model_choice/problems.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/problems.py) | The problems the model and effort rules raise, each worded once for the person who fixes it. | `fail`, `join`, `unknown_model`, `effort_not_accepted`, `effort_without_levels` | none |
| [`config/model_choice/resolve.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/resolve.py) | resolve(): the model and effort one agent runs at, and where each came from. | `ChoiceLike`, `SetBy`, `Resolved`, `LayerChoice`, `resolve`, `preset_parts`, `layer_parts`, `set_by_words` | none |
| [`config/model_choice/roles.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/model_choice/roles.py) | Roles by name: the name of the role in a role file, and the rules on models.roles. | `role_name`, `check_roles` | none |

## config/schema

The JSON Schema of horkos.yaml, and the facts about each key that are read from it.

**Depends on:** none.

**Used by:** none.

**Tests:** [`server/tests/config/schema/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/schema/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/schema/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/__init__.py) | The JSON Schema of horkos.yaml, and the facts about each key that are read from it. | `CANT_EXPRESS`, `NAME_PART`, `SCHEMA_URL`, `SECTIONS_BY_NAME`, `KeyFacts`, `build_schema`, `config_facts`, `facts_pattern` and 6 more | none |
| [`config/schema/build.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/build.py) | build_schema(): the JSON Schema of horkos.yaml, draft 2020-12, written from HorkosConfig. | `build_schema`, `schema_text` | none |
| [`config/schema/example.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/example.py) | The full example of horkos.yaml: every key set. | `full_example` | none |
| [`config/schema/fields.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/fields.py) | One entry for each key of horkos.yaml, read from the schema: what the reference page and `horkos config explain` print. | `KeyFacts`, `facts_pattern`, `config_facts`, `find_facts` | none |
| [`config/schema/model_tables.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/model_tables.py) | The reference page's "Models and effort levels" section, written from the capability table. | `models_section` | none |
| [`config/schema/node.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/node.py) | SchemaNode: one place in the JSON Schema, with every fragment that applies there. | `SchemaNode` | none |
| [`config/schema/reference.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/reference.py) | reference_page(): the Markdown of the configuration reference, written from config_facts(). | `yaml_text`, `reference_page` | none |
| [`config/schema/words.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/schema/words.py) | The schema's keywords in words, as the reference page and explain print them. | `type_words`, `limits_words`, `rules_words`, `value_text` | none |

## config/sections

The sections of horkos.yaml, one file each.

**Depends on:** rooms, text_rules.

**Used by:** none.

**Tests:** none

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/sections/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/__init__.py) | The sections of horkos.yaml, one file each. | nothing | none |
| [`config/sections/agents.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/agents.py) | The agents section: the agents in the room, each with the role file it follows. | `Agent` | none |
| [`config/sections/automatic_backups.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/automatic_backups.py) | backups.automatic: the schedule of automatic backups (P1.1-8), off until you turn it on. | `AutomaticBackups` | none |
| [`config/sections/backups.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/backups.py) | The backups section: where horkos backup writes, and the age keys it encrypts to by default. | `BackupsSection` | none |
| [`config/sections/engine.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/engine.py) | The engine section: what runs the agents' sessions. | `FakeEngine`, `ClaudeCodeEngine`, `ManagedAgentsEngine` | none |
| [`config/sections/files.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/files.py) | The files section: the largest file Horkos keeps, which kinds of file it keeps, the longest file name, what one room may hold, and how file ids are shown. | `FilesSection` | none |
| [`config/sections/logging.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/logging.py) | The logging section: how much Horkos logs, where, and how long the files are kept. | `LoggingSection` | none |
| [`config/sections/messages.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/messages.py) | The messages section: how message ids are shown, how long one message may be, and how many files one may attach. | `MessagesSection` | none |
| [`config/sections/models.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/models.py) | The models section: the model and effort level each agent runs at, chosen in layers. | `Choice`, `Preset`, `ExtraModel`, `ModelsSection` | none |
| [`config/sections/operator.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/operator.py) | The operator section: the one person who gives the GO. | `OperatorSection` | none |
| [`config/sections/paths.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/paths.py) | The paths section: where Horkos keeps its own files. | `PathsSection` | none |
| [`config/sections/project.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/project.py) | The project section: what the room works on. | `ProjectSection` | none |
| [`config/sections/repo_names.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/repo_names.py) | The name types a repos entry holds: a GitHub owner/name, a remote and a branch, each checked by git's and GitHub's rules in horkos.config.refnames, with its JSON Schema pattern beside it. | nothing | none |
| [`config/sections/repos.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/repos.py) | The repos section: every repository the room works in, and the rules across its entries. | `RepoEntry` | none |
| [`config/sections/room_fields.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/room_fields.py) | The types of the rooms section's fields, each with its rule and the rule's schema form: here so rooms.py holds the section and its rule across fields. | nothing | none |
| [`config/sections/rooms.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/rooms.py) | The rooms section: how rooms are named, how long their text may be, how many can be active at once, whether the first one opens by itself, and which changes need a reason. | `RoomsSection` | rooms |
| [`config/sections/server.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/server.py) | The server section: where the room server listens, and whom it believes. | `TlsFiles`, `ServerSection` | none |
| [`config/sections/thread_fields.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/thread_fields.py) | The types of the threads section's fields, each with its rule and the rule's schema form: here so threads.py holds the section and its rule across fields. | nothing | text_rules |
| [`config/sections/threads.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/sections/threads.py) | The threads section: the title every room's main thread shows, how long titles, ids and reasons may be, how many threads can be open in a room, which tags a thread may carry, and which changes need a… | `ThreadsSection` | text_rules |

## config/writer

The config writer: the one way code changes horkos.yaml and role files.

**Depends on:** none.

**Used by:** none.

**Tests:** [`server/tests/config/writer/`](https://github.com/horkoshq/horkos/tree/main/server/tests/config/writer/)

| Module | What it is | Offers | Uses |
| --- | --- | --- | --- |
| [`config/writer/__init__.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/__init__.py) | The config writer: the one way code changes horkos.yaml and role files. | `MAX_ROLE_FILE_BYTES`, `Applied`, `DeleteKey`, `Edit`, `FileChange`, `MoveKey`, `Plan`, `RenameKey` and 5 more | none |
| [`config/writer/apply.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/apply.py) | apply_plan(): write a checked plan's files, every one or none. | `Applied`, `apply_plan` | none |
| [`config/writer/editing.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/editing.py) | Making one edit on horkos.yaml in memory, through the document layer's functions. | `make_edit`, `has` | none |
| [`config/writer/edits.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/edits.py) | The edits a config change is made of: frozen data, checked when made, with a JSON form. | `SetValue`, `DeleteKey`, `RenameKey`, `MoveKey`, `WriteRoleFile`, `edit_from_json` | none |
| [`config/writer/file_change.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/file_change.py) | FileChange: one file of a planned change, before and after. | `FileChange` | none |
| [`config/writer/fingerprint.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/fingerprint.py) | A fingerprint of a file's content as read, so a change is never written over an edit someone made since: the stale check compares the fingerprint taken when the change was planned with one taken just… | `fingerprint`, `read_bytes`, `read_fingerprint` | none |
| [`config/writer/plan.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/plan.py) | plan_change(): a change made in memory and checked, with what it does to each file. | `Plan`, `plan_change` | none |
| [`config/writer/role_files.py`](https://github.com/horkoshq/horkos/blob/main/server/src/horkos/config/writer/role_files.py) | Reading each role file a change writes, as it is before the change: its text, if it's there, and its fingerprint. | `role_file_change` | none |
